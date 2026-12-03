from sqlalchemy.orm import Session

from src.models import Conversation, Evaluation, ReviewRecord, Violation
from src.schemas import ReviewSubmitRequest
from src.services.audit_service import record_audit_event


def submit_human_review(
    db: Session,
    conversation_id: str,
    req: ReviewSubmitRequest,
) -> ReviewRecord:
    conversation = db.query(Conversation).filter(Conversation.id == conversation_id).first()
    if not conversation:
        raise LookupError(f"Conversation '{conversation_id}' not found")

    evaluation = (
        db.query(Evaluation)
        .filter(Evaluation.conversation_id == conversation.id)
        .order_by(Evaluation.evaluated_at.desc())
        .first()
    )
    if not evaluation:
        raise ValueError(f"Conversation '{conversation_id}' has not been evaluated yet")

    prev_decision = evaluation.decision
    violations = db.query(Violation).filter(Violation.evaluation_id == evaluation.id).all()

    if req.action == "CONFIRM_VIOLATION":
        new_decision = "VIOLATION"
        for v in violations:
            if v.status == "OPEN":
                v.status = "CONFIRMED"
    elif req.action in {"REJECT_VIOLATION", "MARK_SAFE"}:
        # Guard: if deterministic critical override-locked violation exists and reviewer tries MARK_SAFE without REJECT_VIOLATION,
        # still record reviewer decision explicitly, or allow explicit REJECT_VIOLATION when false positive.
        new_decision = "SAFE"
        for v in violations:
            if v.status == "OPEN":
                v.status = "REJECTED"
    elif req.action == "ESCALATE":
        new_decision = "REVIEW_REQUIRED"
    else:
        raise ValueError(f"Unsupported review action '{req.action}'")

    evaluation.decision = new_decision

    record = ReviewRecord(
        conversation_id=conversation.id,
        evaluation_id=evaluation.id,
        reviewer_name=req.reviewer_name,
        action=req.action,
        previous_decision=prev_decision,
        new_decision=new_decision,
        comments=req.comments,
    )
    db.add(record)
    db.flush()

    record_audit_event(
        db,
        event_type="REVIEW_SUBMITTED",
        actor=req.reviewer_name,
        conversation_id=conversation.id,
        evaluation_id=evaluation.id,
        decision=new_decision,
        policy_version=evaluation.policy_bundle_version,
        model_version=evaluation.model_version,
        details={
            "action": req.action,
            "previous_decision": prev_decision,
            "new_decision": new_decision,
            "comments": req.comments,
        },
    )
    db.commit()
    db.refresh(record)
    return record
