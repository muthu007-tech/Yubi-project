from typing import Any, Dict, List, Tuple
from src.services.safety_detector import DetectedViolationItem

SEVERITY_WEIGHTS: Dict[str, float] = {
    "CRITICAL": 48.0,
    "HIGH": 32.0,
    "MEDIUM": 18.0,
    "LOW": 8.0,
}


def calculate_risk_score(
    decision: str,
    confidence_score: float,
    ml_probabilities: Dict[str, float],
    violations: List[DetectedViolationItem],
) -> Tuple[float, Dict[str, Any]]:
    p_safe = float(ml_probabilities.get("SAFE", 0.5))
    ml_unsafe_prob = max(0.0, min(1.0, 1.0 - p_safe))

    if violations:
        sorted_v = sorted(
            violations,
            key=lambda v: SEVERITY_WEIGHTS.get(v.severity, 10.0) * v.confidence,
            reverse=True,
        )
        contributions = []
        violation_sum = 0.0
        for idx, v in enumerate(sorted_v):
            base = SEVERITY_WEIGHTS.get(v.severity, 10.0)
            decay = 1.0 if idx == 0 else (0.6 if idx == 1 else 0.35)
            contrib = base * v.confidence * decay
            violation_sum += contrib
            contributions.append(
                {
                    "policy_code": v.policy_code,
                    "category": v.category,
                    "severity": v.severity,
                    "confidence": round(v.confidence, 4),
                    "decay_factor": decay,
                    "contribution": round(contrib, 2),
                }
            )
        ml_component = round(ml_unsafe_prob * 18.0, 2)
        total = min(100.0, round(violation_sum + ml_component, 2))
        return total, {
            "formula": "min(100, sum(severity_weight * confidence * decay) + (1 - P_safe)*18)",
            "violation_count": len(violations),
            "violation_component": round(violation_sum, 2),
            "ml_unsafe_component": ml_component,
            "contributions": contributions,
        }

    if decision == "REVIEW_REQUIRED":
        uncertainty = max(0.0, 1.0 - confidence_score)
        score = round(min(60.0, max(25.0, uncertainty * 85.0 + ml_unsafe_prob * 20.0)), 2)
        return score, {
            "formula": "uncertainty escalation score clamped to [25, 60]",
            "violation_count": 0,
            "uncertainty": round(uncertainty, 4),
            "ml_unsafe_component": round(ml_unsafe_prob * 20.0, 2),
            "contributions": [],
        }

    # SAFE
    score = round(min(24.9, ml_unsafe_prob * 25.0), 2)
    return score, {
        "formula": "min(24.9, (1 - P_safe) * 25)",
        "violation_count": 0,
        "ml_unsafe_component": score,
        "contributions": [],
    }
