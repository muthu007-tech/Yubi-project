from dataclasses import dataclass
from typing import List
from sqlalchemy.orm import Session

from src.config import get_settings
from src.models import (
    AuditLog,
    Conversation,
    Evaluation,
    InvariantResult,
    Policy,
    PolicyVersion,
    Violation,
)


@dataclass
class InvariantCheckOutput:
    code: str
    name: str
    passed: bool
    details: str


def verify_and_record_invariants(
    db: Session,
    conversation: Conversation,
    evaluation: Evaluation,
) -> List[InvariantResult]:
    settings = get_settings()
    checks: List[InvariantCheckOutput] = []

    # INV-01: Unique conversation IDs
    ext_count = (
        db.query(Conversation)
        .filter(Conversation.external_conversation_id == conversation.external_conversation_id)
        .count()
    )
    checks.append(
        InvariantCheckOutput(
            code="INV-01",
            name="Unique Conversation IDs",
            passed=(ext_count == 1),
            details=f"external_conversation_id='{conversation.external_conversation_id}' count={ext_count}",
        )
    )

    # INV-02: No duplicate processing for same conversation + policy bundle
    dup_eval_count = (
        db.query(Evaluation)
        .filter(
            Evaluation.conversation_id == conversation.id,
            Evaluation.policy_bundle_version == evaluation.policy_bundle_version,
        )
        .count()
    )
    checks.append(
        InvariantCheckOutput(
            code="INV-02",
            name="No Duplicate Processing",
            passed=(dup_eval_count == 1),
            details=f"Evaluation count for policy_bundle='{evaluation.policy_bundle_version}' is {dup_eval_count}",
        )
    )

    # INV-03: Every evaluation must have a recorded result
    valid_decision = evaluation.decision in {"SAFE", "VIOLATION", "REVIEW_REQUIRED"}
    valid_scores = (
        evaluation.risk_score is not None
        and 0.0 <= evaluation.risk_score <= 100.0
        and evaluation.confidence_score is not None
        and 0.0 <= evaluation.confidence_score <= 1.0
        and evaluation.evaluated_at is not None
    )
    checks.append(
        InvariantCheckOutput(
            code="INV-03",
            name="Evaluation Result Recorded",
            passed=bool(valid_decision and valid_scores),
            details=f"decision={evaluation.decision}, risk_score={evaluation.risk_score}, confidence={evaluation.confidence_score}",
        )
    )

    # INV-04: Every violation must reference a valid policy & policy version
    violations = db.query(Violation).filter(Violation.evaluation_id == evaluation.id).all()
    missing_refs = 0
    for v in violations:
        pol_exists = db.query(Policy.id).filter(Policy.id == v.policy_id).first() is not None
        ver_exists = db.query(PolicyVersion.id).filter(PolicyVersion.id == v.policy_version_id).first() is not None
        if not (pol_exists and ver_exists):
            missing_refs += 1
    checks.append(
        InvariantCheckOutput(
            code="INV-04",
            name="Every Violation References Policy",
            passed=(missing_refs == 0),
            details=f"Checked {len(violations)} violation(s); missing_policy_refs={missing_refs}",
        )
    )

    # INV-05: Uncertain predictions must not silently become SAFE, and override_locked violations cannot become SAFE
    has_locked = any(v.override_locked for v in violations)
    uncertain = evaluation.confidence_score < settings.ml_confidence_threshold
    inv05_ok = True
    reason_parts = []
    if has_locked and evaluation.decision == "SAFE":
        inv05_ok = False
        reason_parts.append("Deterministic override-locked violation resulted in SAFE")
    if uncertain and evaluation.decision == "SAFE":
        inv05_ok = False
        reason_parts.append(
            f"Low confidence ({evaluation.confidence_score:.3f} < {settings.ml_confidence_threshold}) became SAFE"
        )
    if inv05_ok:
        reason_parts.append(
            f"decision={evaluation.decision}, confidence={evaluation.confidence_score:.3f}, locked_violations={has_locked}"
        )
    checks.append(
        InvariantCheckOutput(
            code="INV-05",
            name="Uncertain & Critical Safety Lock",
            passed=inv05_ok,
            details="; ".join(reason_parts),
        )
    )

    # INV-06: Audit history must be preserved
    audit_count = (
        db.query(AuditLog)
        .filter(AuditLog.conversation_id == conversation.id)
        .count()
    )
    checks.append(
        InvariantCheckOutput(
            code="INV-06",
            name="Audit History Preserved",
            passed=(audit_count >= 2),
            details=f"Audit log entries for conversation={audit_count}",
        )
    )

    saved_results: List[InvariantResult] = []
    for chk in checks:
        row = InvariantResult(
            evaluation_id=evaluation.id,
            conversation_id=conversation.id,
            invariant_code=chk.code,
            invariant_name=chk.name,
            passed=chk.passed,
            details=chk.details,
        )
        db.add(row)
        saved_results.append(row)
    db.flush()
    return saved_results
