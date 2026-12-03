from datetime import datetime, timezone
from typing import Optional
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy.orm import Session, joinedload

from src.config import get_settings
from src.database import get_db
from src.models import Agent, Conversation, Evaluation, Policy, ProcessingJob, Violation
from src.schemas import (
    BatchIngestRequest,
    BatchIngestResponse,
    BatchItemResult,
    ConversationDetailResponse,
    ConversationIngestRequest,
    ConversationSummaryResponse,
    EvaluationResponse,
    ViolationResponse,
)
from src.services.evaluation_pipeline import evaluate_conversation
from src.services.ingestion import DuplicateConversationError, ingest_conversation
from src.services.speech_adapter import transcribe_audio_bytes
from src.workers.tasks import process_conversation_task

router = APIRouter(prefix="/api/v1/conversations", tags=["Conversations"])


def _dispatch_evaluation(db: Session, conv: Conversation, job: ProcessingJob, auto_evaluate: bool):
    if not auto_evaluate:
        return None
    settings = get_settings()
    if settings.celery_task_always_eager:
        job.status = "RUNNING"
        job.attempts = 1
        job.started_at = datetime.now(timezone.utc)
        db.flush()
        ev = evaluate_conversation(db, conv.id, actor="sync_eager_worker")
        job.status = "SUCCEEDED"
        job.completed_at = datetime.now(timezone.utc)
        job.duration_ms = ev.latency_ms
        db.commit()
        return ev

    async_res = process_conversation_task.delay(conv.id, job.id)
    job.celery_task_id = async_res.id
    db.commit()
    return None


@router.post("/ingest", status_code=status.HTTP_201_CREATED)
def ingest_single(req: ConversationIngestRequest, db: Session = Depends(get_db)):
    try:
        conv, job = ingest_conversation(
            db,
            external_conversation_id=req.external_conversation_id,
            agent_code=req.agent_code,
            transcript=req.transcript,
            source_type=req.source_type,
            metadata=req.metadata,
        )
    except DuplicateConversationError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"message": str(exc), "existing_conversation_id": exc.existing_id},
        ) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc

    ev = _dispatch_evaluation(db, conv, job, req.auto_evaluate)
    return {
        "conversation_id": conv.id,
        "external_conversation_id": conv.external_conversation_id,
        "job_id": job.id,
        "status": conv.status,
        "pii_detected_count": conv.pii_detected_count,
        "decision": ev.decision if ev else None,
        "risk_score": ev.risk_score if ev else None,
    }


@router.post("/ingest/batch", response_model=BatchIngestResponse, status_code=status.HTTP_207_MULTI_STATUS)
def ingest_batch(req: BatchIngestRequest, db: Session = Depends(get_db)):
    results = []
    accepted = 0
    duplicates = 0
    failed = 0

    for item in req.conversations:
        try:
            conv, job = ingest_conversation(
                db,
                external_conversation_id=item.external_conversation_id,
                agent_code=item.agent_code,
                transcript=item.transcript,
                source_type="batch",
                metadata=item.metadata,
                actor="batch_ingestion_api",
            )
            ev = _dispatch_evaluation(db, conv, job, item.auto_evaluate)
            accepted += 1
            results.append(
                BatchItemResult(
                    external_conversation_id=item.external_conversation_id,
                    status="ACCEPTED",
                    conversation_id=conv.id,
                    job_id=job.id,
                    decision=ev.decision if ev else None,
                )
            )
        except DuplicateConversationError as exc:
            duplicates += 1
            results.append(
                BatchItemResult(
                    external_conversation_id=item.external_conversation_id,
                    status="DUPLICATE",
                    conversation_id=exc.existing_id,
                    error=str(exc),
                )
            )
        except Exception as exc:
            db.rollback()
            failed += 1
            results.append(
                BatchItemResult(
                    external_conversation_id=item.external_conversation_id,
                    status="FAILED",
                    error=str(exc),
                )
            )

    return BatchIngestResponse(
        total=len(req.conversations),
        accepted=accepted,
        duplicates=duplicates,
        failed=failed,
        results=results,
    )


@router.post("/ingest/audio", status_code=status.HTTP_201_CREATED)
async def ingest_audio(
    external_conversation_id: str = Form(...),
    agent_code: str = Form(...),
    transcript_hint: Optional[str] = Form(default=None),
    auto_evaluate: bool = Form(default=True),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    raw_bytes = await file.read()
    try:
        stt = transcribe_audio_bytes(raw_bytes, file.filename or "audio.wav", transcript_hint=transcript_hint)
        conv, job = ingest_conversation(
            db,
            external_conversation_id=external_conversation_id,
            agent_code=agent_code,
            transcript=stt.transcript,
            source_type="audio",
            metadata={"stt_engine": stt.engine, "sample_rate": stt.sample_rate},
            audio_filename=file.filename,
            audio_duration_sec=stt.duration_sec,
            actor="audio_ingestion_api",
        )
    except DuplicateConversationError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"message": str(exc), "existing_conversation_id": exc.existing_id},
        ) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc

    ev = _dispatch_evaluation(db, conv, job, auto_evaluate)
    return {
        "conversation_id": conv.id,
        "external_conversation_id": conv.external_conversation_id,
        "audio_filename": conv.audio_filename,
        "audio_duration_sec": conv.audio_duration_sec,
        "stt_engine": stt.engine,
        "job_id": job.id,
        "status": conv.status,
        "decision": ev.decision if ev else None,
        "risk_score": ev.risk_score if ev else None,
    }


@router.get("")
def list_conversations(
    q: Optional[str] = Query(default=None),
    decision: Optional[str] = Query(default=None),
    agent_code: Optional[str] = Query(default=None),
    conv_status: Optional[str] = Query(default=None, alias="status"),
    min_risk: Optional[float] = Query(default=None, ge=0.0, le=100.0),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    query = db.query(Conversation).join(Agent).options(
        joinedload(Conversation.agent),
        joinedload(Conversation.evaluations).joinedload(Evaluation.violations),
        joinedload(Conversation.evaluations).joinedload(Evaluation.invariant_results),
    )

    if q:
        like_term = f"%{q.strip()}%"
        query = query.filter(
            (Conversation.external_conversation_id.ilike(like_term))
            | (Conversation.redacted_transcript.ilike(like_term))
            | (Agent.agent_code.ilike(like_term))
        )
    if agent_code:
        query = query.filter(Agent.agent_code == agent_code.strip())
    if conv_status:
        query = query.filter(Conversation.status == conv_status.strip().upper())

    all_convs = query.order_by(Conversation.created_at.desc()).all()

    filtered = []
    for conv in all_convs:
        latest_eval = conv.evaluations[0] if conv.evaluations else None
        if decision and (not latest_eval or latest_eval.decision != decision.upper()):
            continue
        if min_risk is not None and (not latest_eval or latest_eval.risk_score < min_risk):
            continue

        inv_passed = None
        if latest_eval and latest_eval.invariant_results:
            inv_passed = all(i.passed for i in latest_eval.invariant_results)

        filtered.append(
            ConversationSummaryResponse(
                id=conv.id,
                external_conversation_id=conv.external_conversation_id,
                agent_code=conv.agent.agent_code,
                source_type=conv.source_type,
                status=conv.status,
                pii_detected_count=conv.pii_detected_count,
                pii_types_json=conv.pii_types_json or [],
                latest_decision=latest_eval.decision if latest_eval else None,
                latest_risk_score=latest_eval.risk_score if latest_eval else None,
                latest_confidence=latest_eval.confidence_score if latest_eval else None,
                violation_count=len(latest_eval.violations) if latest_eval else 0,
                invariants_passed=inv_passed,
                created_at=conv.created_at,
            )
        )

    total = len(filtered)
    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "items": filtered[offset : offset + limit],
    }


@router.get("/{conversation_id}", response_model=ConversationDetailResponse)
def get_conversation_detail(conversation_id: str, db: Session = Depends(get_db)):
    conv = (
        db.query(Conversation)
        .options(
            joinedload(Conversation.agent),
            joinedload(Conversation.segments),
            joinedload(Conversation.evaluations).joinedload(Evaluation.violations).joinedload(Violation.policy),
            joinedload(Conversation.evaluations).joinedload(Evaluation.invariant_results),
            joinedload(Conversation.reviews),
        )
        .filter(
            (Conversation.id == conversation_id)
            | (Conversation.external_conversation_id == conversation_id)
        )
        .first()
    )
    if not conv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")

    eval_responses = []
    for ev in conv.evaluations:
        viol_responses = []
        for v in ev.violations:
            pol: Optional[Policy] = v.policy
            viol_responses.append(
                ViolationResponse(
                    id=v.id,
                    policy_id=v.policy_id,
                    policy_version_id=v.policy_version_id,
                    policy_code=pol.code if pol else None,
                    policy_name=pol.name if pol else None,
                    segment_id=v.segment_id,
                    category=v.category,
                    severity=v.severity,
                    detector_source=v.detector_source,
                    override_locked=v.override_locked,
                    confidence=v.confidence,
                    matched_text=v.matched_text,
                    explanation=v.explanation,
                    status=v.status,
                    created_at=v.created_at,
                )
            )
        eval_responses.append(
            EvaluationResponse(
                id=ev.id,
                conversation_id=ev.conversation_id,
                decision=ev.decision,
                risk_score=ev.risk_score,
                risk_breakdown_json=ev.risk_breakdown_json,
                confidence_score=ev.confidence_score,
                ml_prediction=ev.ml_prediction,
                ml_probabilities_json=ev.ml_probabilities_json,
                model_version=ev.model_version,
                policy_bundle_version=ev.policy_bundle_version,
                detection_method=ev.detection_method,
                latency_ms=ev.latency_ms,
                evaluated_at=ev.evaluated_at,
                violations=viol_responses,
                invariant_results=ev.invariant_results,
            )
        )

    return ConversationDetailResponse(
        id=conv.id,
        external_conversation_id=conv.external_conversation_id,
        content_hash=conv.content_hash,
        agent_code=conv.agent.agent_code,
        agent_name=conv.agent.name,
        source_type=conv.source_type,
        status=conv.status,
        raw_transcript=conv.raw_transcript,
        normalized_transcript=conv.normalized_transcript,
        redacted_transcript=conv.redacted_transcript,
        pii_detected_count=conv.pii_detected_count,
        pii_types_json=conv.pii_types_json or [],
        audio_filename=conv.audio_filename,
        audio_duration_sec=conv.audio_duration_sec,
        metadata_json=conv.metadata_json or {},
        created_at=conv.created_at,
        segments=conv.segments,
        evaluations=eval_responses,
        reviews=conv.reviews,
    )
