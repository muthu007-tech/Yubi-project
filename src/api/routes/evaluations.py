from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import case, func
from sqlalchemy.orm import Session, joinedload

from src.database import get_db
from src.models import Evaluation, InvariantResult
from src.schemas import EvaluationResponse
from src.services.evaluation_pipeline import evaluate_conversation

router = APIRouter(prefix="/api/v1/evaluations", tags=["Evaluations"])


@router.post("/{conversation_id}/run", response_model=EvaluationResponse)
def run_evaluation(conversation_id: str, db: Session = Depends(get_db)):
    try:
        ev = evaluate_conversation(db, conversation_id, actor="manual_api")
        return (
            db.query(Evaluation)
            .options(joinedload(Evaluation.violations), joinedload(Evaluation.invariant_results))
            .filter(Evaluation.id == ev.id)
            .first()
        )
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get("/invariants/summary")
def invariant_summary(db: Session = Depends(get_db)):
    rows = (
        db.query(
            InvariantResult.invariant_code,
            InvariantResult.invariant_name,
            func.count(InvariantResult.id).label("total"),
            func.sum(case((InvariantResult.passed.is_(True), 1), else_=0)).label("passed"),
        )
        .group_by(InvariantResult.invariant_code, InvariantResult.invariant_name)
        .order_by(InvariantResult.invariant_code.asc())
        .all()
    )
    items = []
    for code, name, total, passed in rows:
        passed_int = int(passed or 0)
        items.append(
            {
                "invariant_code": code,
                "invariant_name": name,
                "total": total,
                "passed": passed_int,
                "failed": total - passed_int,
                "pass_rate_pct": round((passed_int / total) * 100.0, 2) if total else 100.0,
            }
        )
    return {"invariants": items}
