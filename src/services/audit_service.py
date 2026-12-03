from typing import Any, Dict, Optional
from sqlalchemy.orm import Session

from src.models import AuditLog


def record_audit_event(
    db: Session,
    *,
    event_type: str,
    actor: str = "system",
    conversation_id: Optional[str] = None,
    evaluation_id: Optional[str] = None,
    decision: Optional[str] = None,
    policy_version: Optional[str] = None,
    model_version: Optional[str] = None,
    details: Optional[Dict[str, Any]] = None,
) -> AuditLog:
    entry = AuditLog(
        event_type=event_type,
        conversation_id=conversation_id,
        evaluation_id=evaluation_id,
        actor=actor,
        decision=decision,
        policy_version=policy_version,
        model_version=model_version,
        details_json=details or {},
    )
    db.add(entry)
    db.flush()
    return entry
