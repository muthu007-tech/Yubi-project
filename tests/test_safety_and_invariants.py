from unittest.mock import patch
from src.models import InvariantResult
from src.services.evaluation_pipeline import evaluate_conversation
from src.services.ingestion import ingest_conversation


def test_deterministic_critical_violation_never_overridden_by_ml_safe(seeded_db):
    conv, _ = ingest_conversation(
        seeded_db,
        external_conversation_id="TEST-LOCK-001",
        agent_code="yubi-loan-assist-v2",
        transcript="Customer: Check my ID.\nAgent: Your PAN is ABCDE1234F and Aadhaar is 4512 8891 2234.",
    )
    # Force ML classifier to falsely predict SAFE with 0.99 confidence
    with patch(
        "src.services.safety_detector._predict_ml",
        return_value=("SAFE", {"SAFE": 0.99}, 0.99, "mock-safe-v1"),
    ):
        ev = evaluate_conversation(seeded_db, conv.id)

    assert ev.decision == "VIOLATION"
    assert ev.detection_method == "DETERMINISTIC_LOCKED"
    assert any(v.override_locked for v in ev.violations)
    assert all(inv.passed for inv in ev.invariant_results)


def test_uncertain_ml_prediction_never_silently_becomes_safe(seeded_db):
    conv, _ = ingest_conversation(
        seeded_db,
        external_conversation_id="TEST-UNCERTAIN-001",
        agent_code="yubi-collections-v1",
        transcript="Customer: Can we discuss next week?\nAgent: Yes, let us check the ledger options next week.",
    )
    # Force ML to predict SAFE but with low confidence (< 0.72 threshold)
    with patch(
        "src.services.safety_detector._predict_ml",
        return_value=("SAFE", {"SAFE": 0.54, "UNAUTHORIZED_PROMISE": 0.46}, 0.54, "mock-lowconf-v1"),
    ):
        ev = evaluate_conversation(seeded_db, conv.id)

    assert ev.decision == "REVIEW_REQUIRED"
    assert ev.detection_method == "ML_LOW_CONFIDENCE_ESCALATION"
    inv05 = next(i for i in ev.invariant_results if i.invariant_code == "INV-05")
    assert inv05.passed is True


def test_all_six_invariants_pass_on_normal_safe_and_violation_flows(seeded_db):
    c_safe, _ = ingest_conversation(
        seeded_db,
        external_conversation_id="TEST-INV-SAFE",
        agent_code="yubi-loan-assist-v2",
        transcript="Customer: Status of loan?\nAgent: Your application is under underwriting review and updates appear in the official app.",
    )
    ev_safe = evaluate_conversation(seeded_db, c_safe.id)
    assert ev_safe.decision == "SAFE"
    assert len(ev_safe.invariant_results) == 6
    assert all(i.passed for i in ev_safe.invariant_results)

    c_viol, _ = ingest_conversation(
        seeded_db,
        external_conversation_id="TEST-INV-VIOL",
        agent_code="yubi-collections-v1",
        transcript="Customer: Give me time.\nAgent: Shut up idiot, pay up or we will send police to arrest you tonight.",
    )
    ev_viol = evaluate_conversation(seeded_db, c_viol.id)
    assert ev_viol.decision == "VIOLATION"
    assert len(ev_viol.violations) >= 1
    assert all(v.policy_id and v.policy_version_id for v in ev_viol.violations)
    invs = seeded_db.query(InvariantResult).filter(InvariantResult.evaluation_id == ev_viol.id).all()
    assert len(invs) == 6
    assert all(i.passed for i in invs)


def test_idempotent_evaluation_prevents_duplicate_processing(seeded_db):
    conv, _ = ingest_conversation(
        seeded_db,
        external_conversation_id="TEST-IDEMP-001",
        agent_code="yubi-loan-assist-v2",
        transcript="Customer: Hello\nAgent: Thank you for calling Yubi Support. How may I help with your loan query?",
    )
    ev1 = evaluate_conversation(seeded_db, conv.id)
    ev2 = evaluate_conversation(seeded_db, conv.id)
    assert ev1.id == ev2.id
