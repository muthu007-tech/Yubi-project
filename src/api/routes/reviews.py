from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session, joinedload

from src.database import get_db
from src.models import Conversation, Evaluation, ReviewRecord
from src.schemas import ReviewRecordResponse, ReviewSubmitRequest
from src.services.review_service import submit_human_review

router = APIRouter(prefix="/api/v1/reviews", tags=["Human Review"])


@router.get("/queue")
def get_review_queue(
    decision: Optional[str] = Query(default=None),
    include_resolved: bool = Query(default=False),
    db: Session = Depends(get_db),
):
    convs = (
        db.query(Conversation)
        .options(
            joinedload(Conversation.agent),
            joinedload(Conversation.evaluations).joinedload(Evaluation.violations),
            joinedload(Conversation.evaluations).joinedload(Evaluation.invariant_results),
            joinedload(Conversation.reviews),
        )
        .order_by(Conversation.created_at.desc())
        .all()
    )

    queue = []
    for conv in convs:
        latest_eval = conv.evaluations[0] if conv.evaluations else None
        if not latest_eval:
            continue
        if not include_resolved and latest_eval.decision not in {"VIOLATION", "REVIEW_REQUIRED"}:
            continue
        if decision and latest_eval.decision != decision.upper():
            continue

        queue.append(
            {
                "conversation_id": conv.id,
                "external_conversation_id": conv.external_conversation_id,
                "agent_code": conv.agent.agent_code,
                "decision": latest_eval.decision,
                "risk_score": latest_eval.risk_score,
                "confidence_score": latest_eval.confidence_score,
                "detection_method": latest_eval.detection_method,
                "violation_count": len(latest_eval.violations),
                "violations": [
                    {
                        "id": v.id,
                        "category": v.category,
                        "severity": v.severity,
                        "detector_source": v.detector_source,
                        "override_locked": v.override_locked,
                        "status": v.status,
                        "explanation": v.explanation,
                        "matched_text": v.matched_text,
                    }
                    for v in latest_eval.violations
                ],
                "redacted_transcript": conv.redacted_transcript,
                "review_count": len(conv.reviews),
                "latest_review": (
                    {
                        "reviewer_name": conv.reviews[-1].reviewer_name,
                        "action": conv.reviews[-1].action,
                        "comments": conv.reviews[-1].comments,
                        "reviewed_at": conv.reviews[-1].reviewed_at,
                    }
                    if conv.reviews
                    else None
                ),
                "created_at": conv.created_at,
            }
        )
    return {"total": len(queue), "items": queue}


@router.get("/history", response_model=List[ReviewRecordResponse])
def list_review_history(limit: int = Query(default=100, ge=1, le=500), db: Session = Depends(get_db)):
    return (
        db.query(ReviewRecord)
        .order_by(ReviewRecord.reviewed_at.desc())
        .limit(limit)
        .all()
    )


@router.post("/{conversation_id}", response_model=ReviewRecordResponse, status_code=status.HTTP_201_CREATED)
def submit_review(conversation_id: str, req: ReviewSubmitRequest, db: Session = Depends(get_db)):
    try:
        return submit_human_review(db, conversation_id, req)
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
