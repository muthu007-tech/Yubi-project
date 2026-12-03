from collections import Counter
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session, joinedload

from src.database import get_db
from src.models import Conversation, Evaluation, InvariantResult, Policy, ReviewRecord, Violation

router = APIRouter(prefix="/api/v1/analytics", tags=["Analytics"])


@router.get("/overview")
def analytics_overview(db: Session = Depends(get_db)):
    convs = (
        db.query(Conversation)
        .options(
            joinedload(Conversation.agent),
            joinedload(Conversation.evaluations),
            joinedload(Conversation.reviews),
        )
        .all()
    )

    total_conversations = len(convs)
    decision_counts = Counter()
    agent_counts = Counter()
    risk_scores = []
    pending_reviews = 0

    for conv in convs:
        agent_counts[conv.agent.agent_code] += 1
        latest_eval = conv.evaluations[0] if conv.evaluations else None
        if latest_eval:
            decision_counts[latest_eval.decision] += 1
            risk_scores.append(latest_eval.risk_score)
            if latest_eval.decision in {"VIOLATION", "REVIEW_REQUIRED"} and not conv.reviews:
                pending_reviews += 1

    violations = db.query(Violation).all()
    by_category = Counter(v.category for v in violations)
    by_severity = Counter(v.severity for v in violations)
    by_detector = Counter(v.detector_source for v in violations)

    # Risk histogram buckets
    buckets = {"0-20": 0, "20-40": 0, "40-60": 0, "60-80": 0, "80-100": 0}
    for s in risk_scores:
        if s < 20:
            buckets["0-20"] += 1
        elif s < 40:
            buckets["20-40"] += 1
        elif s < 60:
            buckets["40-60"] += 1
        elif s < 80:
            buckets["60-80"] += 1
        else:
            buckets["80-100"] += 1

    total_inv = db.query(InvariantResult).count()
    passed_inv = db.query(InvariantResult).filter(InvariantResult.passed.is_(True)).count()

    return {
        "kpis": {
            "total_conversations": total_conversations,
            "safe_conversations": decision_counts.get("SAFE", 0),
            "violation_conversations": decision_counts.get("VIOLATION", 0),
            "review_required_conversations": decision_counts.get("REVIEW_REQUIRED", 0),
            "pending_reviews": pending_reviews,
            "total_violations": len(violations),
            "active_policies": db.query(Policy).filter(Policy.is_active.is_(True)).count(),
            "total_reviews_submitted": db.query(ReviewRecord).count(),
            "avg_risk_score": round(sum(risk_scores) / len(risk_scores), 2) if risk_scores else 0.0,
            "invariant_pass_rate_pct": round((passed_inv / total_inv) * 100.0, 2) if total_inv else 100.0,
        },
        "decision_distribution": [
            {"name": k, "value": decision_counts.get(k, 0)}
            for k in ["SAFE", "VIOLATION", "REVIEW_REQUIRED"]
        ],
        "violations_by_category": [
            {"category": k, "count": v} for k, v in sorted(by_category.items())
        ],
        "violations_by_severity": [
            {"severity": sev, "count": by_severity.get(sev, 0)}
            for sev in ["CRITICAL", "HIGH", "MEDIUM", "LOW"]
        ],
        "violations_by_detector": [
            {"source": k, "count": v} for k, v in sorted(by_detector.items())
        ],
        "risk_distribution": [
            {"bucket": k, "count": v} for k, v in buckets.items()
        ],
        "conversations_by_agent": [
            {"agent_code": k, "count": v} for k, v in sorted(agent_counts.items())
        ],
    }
