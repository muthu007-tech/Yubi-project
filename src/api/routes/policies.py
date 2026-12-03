from typing import List
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session, joinedload

from src.database import get_db
from src.models import Policy, PolicyVersion
from src.schemas import (
    PolicyCreateRequest,
    PolicyResponse,
    PolicyUpdateRequest,
    PolicyVersionResponse,
)
from src.services.policy_service import create_policy, update_policy

router = APIRouter(prefix="/api/v1/policies", tags=["Policies"])


@router.get("", response_model=List[PolicyResponse])
def list_policies(db: Session = Depends(get_db)):
    return (
        db.query(Policy)
        .options(joinedload(Policy.versions))
        .order_by(Policy.code.asc())
        .all()
    )


@router.post("", response_model=PolicyResponse, status_code=status.HTTP_201_CREATED)
def create_new_policy(req: PolicyCreateRequest, db: Session = Depends(get_db)):
    try:
        policy = create_policy(db, req, actor="policy_api")
        return (
            db.query(Policy)
            .options(joinedload(Policy.versions))
            .filter(Policy.id == policy.id)
            .first()
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.patch("/{policy_id}", response_model=PolicyResponse)
def update_existing_policy(policy_id: str, req: PolicyUpdateRequest, db: Session = Depends(get_db)):
    try:
        policy = update_policy(db, policy_id, req, actor="policy_api")
        return (
            db.query(Policy)
            .options(joinedload(Policy.versions))
            .filter(Policy.id == policy.id)
            .first()
        )
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get("/{policy_id}/versions", response_model=List[PolicyVersionResponse])
def list_policy_versions(policy_id: str, db: Session = Depends(get_db)):
    policy = db.query(Policy).filter(Policy.id == policy_id).first()
    if not policy:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Policy not found")
    return (
        db.query(PolicyVersion)
        .filter(PolicyVersion.policy_id == policy_id)
        .order_by(PolicyVersion.version_number.desc())
        .all()
    )
