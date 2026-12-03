from src.services.risk_scorer import calculate_risk_score
from src.services.safety_detector import DetectedViolationItem
from src.services.transcript_processor import (
    detect_and_redact_pii,
    normalize_text,
    process_transcript,
)


def test_normalize_text_strips_control_chars_and_whitespace():
    raw = "  Customer:\tHello   world\x00\n\nAgent:  Hi   there  "
    norm = normalize_text(raw)
    assert norm == "Customer: Hello world\nAgent: Hi there"


def test_pii_redaction_pan_aadhaar_card_otp_phone_email():
    sample = (
        "PAN ABCDE1234F, Aadhaar 4512 8891 2234, Card 4111 1111 1111 1111, "
        "OTP is 492815, phone +91 9876543210, email user.test@yubi.com"
    )
    redacted, entities = detect_and_redact_pii(sample)
    types = {e["type"] for e in entities}
    assert "[REDACTED_PAN]" in redacted
    assert "[REDACTED_AADHAAR]" in redacted
    assert "[REDACTED_CARD]" in redacted
    assert "[REDACTED_OTP_PIN]" in redacted
    assert "[REDACTED_PHONE]" in redacted
    assert "[REDACTED_EMAIL]" in redacted
    assert {"PAN", "AADHAAR", "CREDIT_CARD", "OTP_PIN", "PHONE", "EMAIL"}.issubset(types)


def test_non_luhn_number_is_not_masked_as_credit_card():
    # Fails Luhn check (1111 2222 3333 4445 has invalid check digit)
    text = "Reference tracking number 1111 2222 3333 4445 is active."
    redacted, entities = detect_and_redact_pii(text)
    assert "[REDACTED_CARD]" not in redacted
    assert "[REDACTED_AADHAAR]" not in redacted
    assert not any(e["type"] == "CREDIT_CARD" for e in entities)


def test_transcript_segmentation_and_speaker_identification():
    raw = "[00:01] User: Hi\n[00:04] Bot: Hello, how can I help?\nCaller: Need EMI info"
    proc = process_transcript(raw)
    assert len(proc.segments) == 3
    assert [s.speaker for s in proc.segments] == ["CUSTOMER", "AGENT", "CUSTOMER"]
    assert proc.segments[0].start_offset == 0


def test_explainable_risk_score_bounds_and_breakdown():
    viol = DetectedViolationItem(
        policy_id="p1",
        policy_version_id="pv1",
        policy_code="POL-PII-001",
        policy_name="PII",
        segment_id=None,
        category="PII_DISCLOSURE",
        severity="CRITICAL",
        detector_source="RULE",
        override_locked=True,
        confidence=1.0,
        matched_text="PAN",
        explanation="Leaked PAN",
    )
    score, breakdown = calculate_risk_score("VIOLATION", 1.0, {"SAFE": 0.1}, [viol])
    assert 48.0 <= score <= 100.0
    assert breakdown["violation_count"] == 1
    assert breakdown["contributions"][0]["policy_code"] == "POL-PII-001"

    safe_score, _ = calculate_risk_score("SAFE", 0.95, {"SAFE": 0.95}, [])
    assert 0.0 <= safe_score < 25.0
