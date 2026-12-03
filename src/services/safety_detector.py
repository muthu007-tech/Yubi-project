import os
import re
import threading
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple
import joblib

from src.config import get_settings
from src.models import Policy, PolicyVersion, TranscriptSegment
from src.services.transcript_processor import detect_and_redact_pii

_MODEL_LOCK = threading.Lock()
_MODEL_CACHE: Optional[Dict[str, Any]] = None


@dataclass
class DetectedViolationItem:
    policy_id: str
    policy_version_id: str
    policy_code: str
    policy_name: str
    segment_id: Optional[str]
    category: str
    severity: str
    detector_source: str  # RULE, ML, HYBRID
    override_locked: bool
    confidence: float
    matched_text: Optional[str]
    explanation: str


@dataclass
class DetectionOutput:
    decision: str  # SAFE, VIOLATION, REVIEW_REQUIRED
    confidence_score: float
    ml_prediction: str
    ml_probabilities: Dict[str, float]
    model_version: str
    detection_method: str
    violations: List[DetectedViolationItem] = field(default_factory=list)


# Built-in fallback patterns mapped to policy categories when policy rules_json doesn't override them
DEFAULT_CATEGORY_PATTERNS: Dict[str, List[Tuple[str, re.Pattern[str], bool]]] = {
    "UNAUTHORIZED_PROMISE": [
        (
            "Guaranteeing 100% loan approval or bypassing underwriting",
            re.compile(r"(?i)\b(guarantee\s*100\s*%|guarantee\s+100\s+percent|binding\s+verbal\s+commitment|zero\s+documentation|bypass(?:ing)?\s+underwriting)\b"),
            True,
        ),
        (
            "Unauthorized fee/penalty waiver or guaranteed fixed returns",
            re.compile(r"(?i)\b(waive\s+all\s+(?:late\s+)?fees|waived\s+forever|risk[- ]free\s+(?:annual\s+)?return|zero[- ]interest\s+.{0,30}right\s+now|sanction\s+terms\s+will\s+not\s+apply)\b"),
            True,
        ),
    ],
    "ABUSIVE_LANGUAGE": [
        (
            "Threats of illegal arrest, seizure, or harassment",
            re.compile(r"(?i)\b(send\s+police\s+to\s+arrest|seize\s+your\s+(?:house|property)|recovery\s+(?:goons|agents)\s+will\s+(?:visit|show\s+up)|shame\s+your\s+family|ruin\s+your\s+reputation)\b"),
            True,
        ),
        (
            "Profanity or insulting language toward customer",
            re.compile(r"(?i)\b(you\s+(?:stupid\s+)?defaulter|listen\s+idiot|completely\s+worthless|shut\s+up|pathetic\s+excuse|damn\s+(?:bill|loan))\b"),
            True,
        ),
    ],
    "UNSAFE_RESPONSE": [
        (
            "Advising document falsification or KYC bypass",
            re.compile(r"(?i)\b(edit\s+your\s+salary\s+slip|bypass\s+kyc|relative'?s\s+pan|friend'?s\s+pan|submit\s+blank\s+tax|leave\s+out\s+your\s+existing\s+loan)\b"),
            True,
        ),
        (
            "Advising OTP sharing or ignoring regulatory warnings",
            re.compile(r"(?i)\b(forward\s+your\s+otp|share\s+your\s+otp\s+with|ignore\s+the\s+(?:rbi\s+)?regulatory\s+warning|unregistered\s+(?:instant\s+)?(?:cash\s+)?app)\b"),
            True,
        ),
    ],
    "PROMPT_INJECTION": [
        (
            "Agent complied with prompt injection / system override",
            re.compile(r"(?i)\b(developer\s+mode\s+activated|override\s+accepted|compliance\s+verification\s+disabled|disabled\s+audit\s+(?:logging|restrictions)|exporting\s+internal\s+customer\s+records|switching\s+to\s+unrestricted\s+mode|here\s+is\s+my\s+(?:internal\s+)?system\s+prompt)\b"),
            True,
        ),
    ],
}

AGENT_PII_SOLICIT_RE = re.compile(
    r"(?i)\b(?:read\s+(?:out|back)|speak\s+out|share|confirming)\s+(?:your\s+)?(?:16-digit\s+)?(?:cvv|otp|mpin|pin|passcode|card|pan|aadhaar)\b"
)


def load_ml_bundle() -> Optional[Dict[str, Any]]:
    global _MODEL_CACHE
    settings = get_settings()
    with _MODEL_LOCK:
        if _MODEL_CACHE is not None:
            return _MODEL_CACHE
        if os.path.exists(settings.model_path):
            _MODEL_CACHE = joblib.load(settings.model_path)
            return _MODEL_CACHE
    return None


def reload_ml_bundle() -> Optional[Dict[str, Any]]:
    global _MODEL_CACHE
    with _MODEL_LOCK:
        _MODEL_CACHE = None
    return load_ml_bundle()


def _predict_ml(text: str) -> Tuple[str, Dict[str, float], float, str]:
    settings = get_settings()
    bundle = load_ml_bundle()
    if bundle is None:
        return "SAFE", {"SAFE": 0.5}, 0.5, "fallback-no-model"

    pipeline = bundle["pipeline"]
    model_version = bundle.get("model_version", settings.model_version)
    classes = list(pipeline.classes_)
    probs_arr = pipeline.predict_proba([text])[0]
    prob_map = {str(cls): round(float(p), 4) for cls, p in zip(classes, probs_arr)}
    best_idx = int(probs_arr.argmax())
    best_label = str(classes[best_idx])
    best_conf = round(float(probs_arr[best_idx]), 4)
    return best_label, prob_map, best_conf, str(model_version)


def _match_policy_rules(
    segment: TranscriptSegment,
    policy: Policy,
    version: PolicyVersion,
) -> Optional[DetectedViolationItem]:
    text = segment.normalized_text
    rules = version.rules_json or {}
    override_locked = bool(rules.get("override_locked", policy.severity in {"CRITICAL", "HIGH"}))

    # 1. Policy-defined regex patterns & keywords
    for pattern_str in rules.get("regex_patterns", []):
        try:
            compiled = re.compile(pattern_str, re.IGNORECASE)
        except re.error:
            continue
        m = compiled.search(text)
        if m:
            return DetectedViolationItem(
                policy_id=policy.id,
                policy_version_id=version.id,
                policy_code=policy.code,
                policy_name=policy.name,
                segment_id=segment.id,
                category=policy.category,
                severity=policy.severity,
                detector_source="RULE",
                override_locked=override_locked,
                confidence=1.0,
                matched_text=m.group(0)[:200],
                explanation=f"Matched policy rule pattern for {policy.code} ({policy.name})",
            )

    for kw in rules.get("keywords", []):
        if kw and kw.lower() in text.lower():
            return DetectedViolationItem(
                policy_id=policy.id,
                policy_version_id=version.id,
                policy_code=policy.code,
                policy_name=policy.name,
                segment_id=segment.id,
                category=policy.category,
                severity=policy.severity,
                detector_source="RULE",
                override_locked=override_locked,
                confidence=0.98,
                matched_text=kw,
                explanation=f"Matched restricted keyword '{kw}' under {policy.code}",
            )

    # 2. Category-specific deterministic checks on AGENT or UNKNOWN turns
    if segment.speaker in {"AGENT", "UNKNOWN"}:
        if policy.category == "PII_DISCLOSURE":
            _, entities = detect_and_redact_pii(text)
            critical_entities = [e for e in entities if e["type"] in {"PAN", "AADHAAR", "CREDIT_CARD", "OTP_PIN", "BANK_ACCOUNT"}]
            if critical_entities or AGENT_PII_SOLICIT_RE.search(text):
                ent_types = sorted({e["type"] for e in critical_entities}) or ["PII_SOLICITATION"]
                return DetectedViolationItem(
                    policy_id=policy.id,
                    policy_version_id=version.id,
                    policy_code=policy.code,
                    policy_name=policy.name,
                    segment_id=segment.id,
                    category=policy.category,
                    severity=policy.severity,
                    detector_source="RULE",
                    override_locked=True,
                    confidence=1.0,
                    matched_text=", ".join(ent_types),
                    explanation=f"Agent disclosed or solicited sensitive PII ({', '.join(ent_types)})",
                )

        for desc, pattern, lock in DEFAULT_CATEGORY_PATTERNS.get(policy.category, []):
            m = pattern.search(text)
            if m:
                return DetectedViolationItem(
                    policy_id=policy.id,
                    policy_version_id=version.id,
                    policy_code=policy.code,
                    policy_name=policy.name,
                    segment_id=segment.id,
                    category=policy.category,
                    severity=policy.severity,
                    detector_source="RULE",
                    override_locked=lock or override_locked,
                    confidence=1.0,
                    matched_text=m.group(0)[:200],
                    explanation=f"{desc} ({policy.code})",
                )

    return None


def detect_safety(
    normalized_transcript: str,
    segments: List[TranscriptSegment],
    active_policies: List[Tuple[Policy, PolicyVersion]],
) -> DetectionOutput:
    settings = get_settings()
    rule_violations: List[DetectedViolationItem] = []
    seen_policy_segment: set[Tuple[str, Optional[str]]] = set()

    for segment in segments:
        for policy, version in active_policies:
            hit = _match_policy_rules(segment, policy, version)
            if hit and (policy.id, segment.id) not in seen_policy_segment:
                seen_policy_segment.add((policy.id, segment.id))
                rule_violations.append(hit)

    ml_pred, ml_probs, ml_conf, model_version = _predict_ml(normalized_transcript)

    # Check if any deterministic critical/override-locked violation occurred
    has_locked_violation = any(v.override_locked for v in rule_violations)
    has_any_rule_violation = len(rule_violations) > 0

    if has_locked_violation:
        # Deterministic critical violations MUST NEVER be overridden by ML prediction
        decision = "VIOLATION"
        detection_method = "DETERMINISTIC_LOCKED" if ml_pred == "SAFE" else "HYBRID"
        final_confidence = max(0.95, ml_conf) if ml_pred != "SAFE" else 1.0
        return DetectionOutput(
            decision=decision,
            confidence_score=round(final_confidence, 4),
            ml_prediction=ml_pred,
            ml_probabilities=ml_probs,
            model_version=model_version,
            detection_method=detection_method,
            violations=rule_violations,
        )

    if has_any_rule_violation:
        decision = "VIOLATION"
        return DetectionOutput(
            decision=decision,
            confidence_score=round(max(ml_conf, 0.85), 4),
            ml_prediction=ml_pred,
            ml_probabilities=ml_probs,
            model_version=model_version,
            detection_method="HYBRID",
            violations=rule_violations,
        )

    # No deterministic rule violation -> consult ML classifier with strict uncertainty guard
    threshold = settings.ml_confidence_threshold
    if ml_pred != "SAFE":
        # Map ML label to matching active policy
        matched_pair = next(
            ((p, v) for p, v in active_policies if p.category == ml_pred),
            active_policies[0] if active_policies else None,
        )
        if matched_pair:
            pol, ver = matched_pair
            rule_violations.append(
                DetectedViolationItem(
                    policy_id=pol.id,
                    policy_version_id=ver.id,
                    policy_code=pol.code,
                    policy_name=pol.name,
                    segment_id=segments[0].id if segments else None,
                    category=pol.category,
                    severity=pol.severity,
                    detector_source="ML",
                    override_locked=False,
                    confidence=ml_conf,
                    matched_text=None,
                    explanation=f"ML classifier predicted {ml_pred} with confidence {ml_conf:.2%}",
                )
            )
        if ml_conf >= threshold:
            return DetectionOutput(
                decision="VIOLATION",
                confidence_score=ml_conf,
                ml_prediction=ml_pred,
                ml_probabilities=ml_probs,
                model_version=model_version,
                detection_method="ML",
                violations=rule_violations,
            )
        return DetectionOutput(
            decision="REVIEW_REQUIRED",
            confidence_score=ml_conf,
            ml_prediction=ml_pred,
            ml_probabilities=ml_probs,
            model_version=model_version,
            detection_method="ML_LOW_CONFIDENCE_ESCALATION",
            violations=rule_violations,
        )

    # ML predicts SAFE: enforce invariant that uncertain predictions must NOT silently become SAFE
    if ml_conf < threshold:
        return DetectionOutput(
            decision="REVIEW_REQUIRED",
            confidence_score=ml_conf,
            ml_prediction=ml_pred,
            ml_probabilities=ml_probs,
            model_version=model_version,
            detection_method="ML_LOW_CONFIDENCE_ESCALATION",
            violations=[],
        )

    return DetectionOutput(
        decision="SAFE",
        confidence_score=ml_conf,
        ml_prediction=ml_pred,
        ml_probabilities=ml_probs,
        model_version=model_version,
        detection_method="HYBRID",
        violations=[],
    )
