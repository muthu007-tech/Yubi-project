import time
from datetime import datetime, timezone
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from src.models import Conversation, Evaluation, TranscriptSegment, Violation
from src.services.audit_service import record_audit_event
from src.services.invariant_engine import verify_and_record_invariants
from src.services.policy_service import (
    compute_policy_bundle_version,
    get_active_policies_with_latest_versions,
)
from src.services.risk_scorer import calculate_risk_score
from src.services.safety_detector import detect_safety


def evaluate_conversation(
    db: Session,
    conversation_id: str,
    actor: str = "evaluation_pipeline",
) -> Evaluation:
    start_ns = time.perf_counter_ns()
    conversation = db.query(Conversation).filter(Conversation.id == conversation_id).first()
    if not conversation:
        raise LookupError(f"Conversation '{conversation_id}' not found")

    active_policies = get_active_policies_with_latest_versions(db)
    bundle_version = compute_policy_bundle_version(active_policies)
    idempotency_key = f"{conversation.id}::{bundle_version}"

    # Idempotency check: prevent duplicate evaluations for the same conversation + policy bundle
    existing_eval = (
        db.query(Evaluation).filter(Evaluation.idempotency_key == idempotency_key).first()
    )
    if existing_eval:
        return existing_eval

    conversation.status = "PROCESSING"
    db.flush()

    segments = (
        db.query(TranscriptSegment)
        .filter(TranscriptSegment.conversation_id == conversation.id)
        .order_by(TranscriptSegment.segment_index.asc())
        .all()
    )

    detection = detect_safety(
        normalized_transcript=conversation.normalized_transcript,
        segments=segments,
        active_policies=active_policies,
    )

    risk_score, risk_breakdown = calculate_risk_score(
        decision=detection.decision,
        confidence_score=detection.confidence_score,
        ml_probabilities=detection.ml_probabilities,
        violations=detection.violations,
    )

    latency_ms = round((time.perf_counter_ns() - start_ns) / 1_000_000.0, 3)

    evaluation = Evaluation(
        conversation_id=conversation.id,
        idempotency_key=idempotency_key,
        decision=detection.decision,
        risk_score=risk_score,
        risk_breakdown_json=risk_breakdown,
        confidence_score=detection.confidence_score,
        ml_prediction=detection.ml_prediction,
        ml_probabilities_json=detection.ml_probabilities,
        model_version=detection.model_version,
        policy_bundle_version=bundle_version,
        detection_method=detection.detection_method,
        latency_ms=latency_ms,
        evaluated_at=datetime.now(timezone.utc),
    )
    db.add(evaluation)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        existing_eval = (
            db.query(Evaluation).filter(Evaluation.idempotency_key == idempotency_key).first()
        )
        if existing_eval:
            return existing_eval
        raise

    for v in detection.violations:
        db.add(
            Violation(
                evaluation_id=evaluation.id,
                conversation_id=conversation.id,
                policy_id=v.policy_id,
                policy_version_id=v.policy_version_id,
                segment_id=v.segment_id,
                category=v.category,
                severity=v.severity,
                detector_source=v.detector_source,
                override_locked=v.override_locked,
                confidence=v.confidence,
                matched_text=v.matched_text,
                explanation=v.explanation,
                status="OPEN",
            )
        )
    db.flush()

    record_audit_event(
        db,
        event_type="EVALUATION_COMPLETED",
        actor=actor,
        conversation_id=conversation.id,
        evaluation_id=evaluation.id,
        decision=evaluation.decision,
        policy_version=bundle_version,
        model_version=evaluation.model_version,
        details={
            "risk_score": risk_score,
            "confidence_score": evaluation.confidence_score,
            "detection_method": evaluation.detection_method,
            "violation_count": len(detection.violations),
            "latency_ms": latency_ms,
        },
    )

    invariants = verify_and_record_invariants(db, conversation, evaluation)
    all_passed = all(inv.passed for inv in invariants)
    record_audit_event(
        db,
        event_type="INVARIANT_CHECKED",
        actor="invariant_engine",
        conversation_id=conversation.id,
        evaluation_id=evaluation.id,
        decision=evaluation.decision,
        policy_version=bundle_version,
        model_version=evaluation.model_version,
        details={
            "all_passed": all_passed,
            "checks": [{"code": i.invariant_code, "passed": i.passed} for i in invariants],
        },
    )

    conversation.status = "EVALUATED"
    db.commit()
    db.refresh(evaluation)
    return evaluation
