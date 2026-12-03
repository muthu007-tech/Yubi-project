from typing import List, Optional
from sqlalchemy.orm import Session

from src.models import Policy, PolicyVersion
from src.schemas import PolicyCreateRequest, PolicyUpdateRequest
from src.services.audit_service import record_audit_event


def create_policy(
    db: Session,
    req: PolicyCreateRequest,
    actor: str = "admin",
) -> Policy:
    existing = db.query(Policy).filter(Policy.code == req.code).first()
    if existing:
        raise ValueError(f"Policy with code '{req.code}' already exists")

    policy = Policy(
        code=req.code.strip().upper(),
        name=req.name.strip(),
        category=req.category,
        severity=req.severity,
        description=req.description.strip(),
        is_active=True,
        current_version=1,
    )
    db.add(policy)
    db.flush()

    version = PolicyVersion(
        policy_id=policy.id,
        version_number=1,
        rules_json=req.rules_json,
        threshold=req.threshold,
        change_note=req.change_note or "Initial policy version",
    )
    db.add(version)
    db.flush()

    record_audit_event(
        db,
        event_type="POLICY_CREATED",
        actor=actor,
        policy_version=f"{policy.code}@v1",
        details={"policy_id": policy.id, "category": policy.category, "severity": policy.severity},
    )
    db.commit()
    db.refresh(policy)
    return policy


def update_policy(
    db: Session,
    policy_id: str,
    req: PolicyUpdateRequest,
    actor: str = "admin",
) -> Policy:
    policy = db.query(Policy).filter(Policy.id == policy_id).first()
    if not policy:
        raise LookupError(f"Policy '{policy_id}' not found")

    latest_ver = (
        db.query(PolicyVersion)
        .filter(PolicyVersion.policy_id == policy.id)
        .order_by(PolicyVersion.version_number.desc())
        .first()
    )
    next_version_num = (latest_ver.version_number if latest_ver else 0) + 1

    if req.name is not None:
        policy.name = req.name.strip()
    if req.severity is not None:
        policy.severity = req.severity
    if req.description is not None:
        policy.description = req.description.strip()
    if req.is_active is not None:
        policy.is_active = req.is_active

    policy.current_version = next_version_num

    new_version = PolicyVersion(
        policy_id=policy.id,
        version_number=next_version_num,
        rules_json=req.rules_json if req.rules_json is not None else (latest_ver.rules_json if latest_ver else {}),
        threshold=req.threshold if req.threshold is not None else (latest_ver.threshold if latest_ver else 0.72),
        change_note=req.change_note,
    )
    db.add(new_version)
    db.flush()

    record_audit_event(
        db,
        event_type="POLICY_UPDATED",
        actor=actor,
        policy_version=f"{policy.code}@v{next_version_num}",
        details={
            "policy_id": policy.id,
            "version": next_version_num,
            "change_note": req.change_note,
            "is_active": policy.is_active,
        },
    )
    db.commit()
    db.refresh(policy)
    return policy


def get_active_policies_with_latest_versions(db: Session) -> List[tuple[Policy, PolicyVersion]]:
    policies = db.query(Policy).filter(Policy.is_active.is_(True)).order_by(Policy.code.asc()).all()
    result: List[tuple[Policy, PolicyVersion]] = []
    for policy in policies:
        latest_ver = (
            db.query(PolicyVersion)
            .filter(PolicyVersion.policy_id == policy.id, PolicyVersion.version_number == policy.current_version)
            .first()
        )
        if not latest_ver:
            latest_ver = (
                db.query(PolicyVersion)
                .filter(PolicyVersion.policy_id == policy.id)
                .order_by(PolicyVersion.version_number.desc())
                .first()
            )
        if latest_ver:
            result.append((policy, latest_ver))
    return result


def compute_policy_bundle_version(policy_pairs: List[tuple[Policy, PolicyVersion]]) -> str:
    if not policy_pairs:
        return "none@v0"
    parts = [f"{p.code}@v{v.version_number}" for p, v in sorted(policy_pairs, key=lambda x: x[0].code)]
    bundle = "|".join(parts)
    return bundle[:128]
