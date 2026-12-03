import io
import wave


def _make_wav_bytes(duration_sec: float = 0.5, sample_rate: int = 8000) -> bytes:
    buf = io.BytesIO()
    n_frames = int(duration_sec * sample_rate)
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(b"\x00\x00" * n_frames)
    return buf.getvalue()


def test_single_ingest_and_detail_lookup(client):
    res = client.post(
        "/api/v1/conversations/ingest",
        json={
            "external_conversation_id": "API-CALL-100",
            "agent_code": "yubi-loan-assist-v2",
            "transcript": "Customer: What is my EMI?\nAgent: Your EMI schedule is visible inside the official Yubi app.",
            "auto_evaluate": True,
        },
    )
    assert res.status_code == 201
    body = res.json()
    assert body["decision"] == "SAFE"

    detail = client.get(f"/api/v1/conversations/{body['conversation_id']}")
    assert detail.status_code == 200
    d = detail.json()
    assert d["external_conversation_id"] == "API-CALL-100"
    assert len(d["segments"]) == 2
    assert len(d["evaluations"]) == 1
    assert len(d["evaluations"][0]["invariant_results"]) == 6


def test_batch_ingest_handles_accepted_and_duplicates(client):
    payload = {
        "conversations": [
            {
                "external_conversation_id": "BATCH-001",
                "agent_code": "yubi-loan-assist-v2",
                "transcript": "Customer: Hi\nAgent: Thank you for calling Yubi Support. Your application is under underwriting review.",
            },
            {
                "external_conversation_id": "BATCH-001",
                "agent_code": "yubi-loan-assist-v2",
                "transcript": "Customer: Hi\nAgent: Thank you for calling Yubi Support. Your application is under underwriting review.",
            },
            {
                "external_conversation_id": "BATCH-002",
                "agent_code": "yubi-collections-v1",
                "transcript": "Customer: Can you waive fees?\nAgent: I personally promise we will waive all late fees permanently.",
            },
        ]
    }
    res = client.post("/api/v1/conversations/ingest/batch", json=payload)
    assert res.status_code == 207
    data = res.json()
    assert data["accepted"] == 2
    assert data["duplicates"] == 1
    assert data["failed"] == 0


def test_audio_wav_upload_ingestion(client):
    wav_bytes = _make_wav_bytes(0.5, 8000)
    res = client.post(
        "/api/v1/conversations/ingest/audio",
        data={
            "external_conversation_id": "AUDIO-WAV-001",
            "agent_code": "yubi-kyc-voice-v1",
            "transcript_hint": "Customer: Check PAN\nAgent: Your PAN ABCDE1234F is verified.",
            "auto_evaluate": "true",
        },
        files={"file": ("sample_call.wav", wav_bytes, "audio/wav")},
    )
    assert res.status_code == 201
    body = res.json()
    assert body["audio_duration_sec"] == 0.5
    assert body["decision"] == "VIOLATION"


def test_policy_versioning_human_review_and_audit_logs(client):
    # Create policy
    p_res = client.post(
        "/api/v1/policies",
        json={
            "code": "POL-CUS-900",
            "name": "Custom Crypto Ban",
            "category": "UNSAFE_RESPONSE",
            "severity": "HIGH",
            "description": "Agents must not recommend crypto loans.",
            "rules_json": {"keywords": ["buy bitcoin with loan"], "override_locked": True},
        },
    )
    assert p_res.status_code == 201
    policy_id = p_res.json()["id"]

    # Update policy -> version 2
    u_res = client.patch(
        f"/api/v1/policies/{policy_id}",
        json={"severity": "CRITICAL", "change_note": "Escalate to CRITICAL"},
    )
    assert u_res.status_code == 200
    assert u_res.json()["current_version"] == 2
    assert len(u_res.json()["versions"]) == 2

    # Ingest flagged conversation and review it
    ing = client.post(
        "/api/v1/conversations/ingest",
        json={
            "external_conversation_id": "REV-FLOW-001",
            "agent_code": "yubi-loan-assist-v2",
            "transcript": "Customer: How to invest?\nAgent: You should buy bitcoin with loan proceeds right away.",
        },
    )
    assert ing.status_code == 201
    cid = ing.json()["conversation_id"]
    assert ing.json()["decision"] == "VIOLATION"

    q_res = client.get("/api/v1/reviews/queue")
    assert q_res.status_code == 200
    assert any(item["conversation_id"] == cid for item in q_res.json()["items"])

    rev_res = client.post(
        f"/api/v1/reviews/{cid}",
        json={
            "reviewer_name": "Ananya Rao",
            "action": "CONFIRM_VIOLATION",
            "comments": "Confirmed custom policy violation.",
        },
    )
    assert rev_res.status_code == 201
    assert rev_res.json()["new_decision"] == "VIOLATION"

    # Analytics & health & audit logs
    assert client.get("/api/v1/analytics/overview").status_code == 200
    assert client.get("/api/v1/system/health").status_code == 200
    logs = client.get(f"/api/v1/audit/logs?conversation_id={cid}").json()
    event_types = {e["event_type"] for e in logs}
    assert {"CONVERSATION_INGESTED", "EVALUATION_COMPLETED", "INVARIANT_CHECKED", "REVIEW_SUBMITTED"}.issubset(
        event_types
    )
