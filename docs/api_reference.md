# API Reference — Yubi AI Voice Agent Safety & Invariant Verification

Base URL: `http://localhost:8000` (Interactive OpenAPI docs available at `/docs`)

## 1. Health & System Telemetry
- `GET /health` — Lightweight liveness probe (`{"status": "ok"}`).
- `GET /api/v1/system/health` — Returns PostgreSQL status, Redis status & `queue_depth`, active Celery worker count, job counts (`queued`, `running`, `succeeded`, `failed`), latency (`avg_latency_ms`, `p95_latency_ms`), process memory RSS, invariant pass rate, and ML model metrics.

## 2. Conversation Ingestion & Exploration
- `POST /api/v1/conversations/ingest` — Ingest a single text transcript (`external_conversation_id`, `agent_code`, `transcript`, `source_type`, `metadata`, `auto_evaluate`). Returns `201 Created`, `409 Conflict` on duplicate ID or content hash, `422` on empty/malformed input.
- `POST /api/v1/conversations/ingest/batch` — Batch ingest up to 500 conversations (`207 Multi-Status` with per-item `ACCEPTED`, `DUPLICATE`, `FAILED` results).
- `POST /api/v1/conversations/ingest/audio` — Multipart audio upload (`.wav`, `.mp3`, `.ogg`, `.flac`, `.m4a`, `.txt`) with optional `transcript_hint` (or Whisper transcription when `ENABLE_WHISPER=true`).
- `GET /api/v1/conversations` — Search and filter by `q`, `decision`, `agent_code`, `status`, `min_risk`, `limit`, `offset`.
- `GET /api/v1/conversations/{conversation_id}` — Full conversation detail including normalized/redacted `segments`, `evaluations`, `violations`, `invariant_results`, and `reviews`.

## 3. Policies & Versioning
- `GET /api/v1/policies` — List all policies with version histories.
- `POST /api/v1/policies` — Create a new safety policy (`code`, `name`, `category`, `severity`, `description`, `rules_json`, `threshold`), initializing version 1 and writing a `POLICY_CREATED` audit log.
- `PATCH /api/v1/policies/{policy_id}` — Update policy metadata or rules, creating an immutable new `PolicyVersion` and writing a `POLICY_UPDATED` audit log.
- `GET /api/v1/policies/{policy_id}/versions` — Retrieve all immutable versions for a policy.

## 4. Evaluations & Invariants
- `POST /api/v1/evaluations/{conversation_id}/run` — Trigger idempotent evaluation under the active policy bundle.
- `GET /api/v1/evaluations/invariants/summary` — Aggregate pass/fail counts for `INV-01` through `INV-06`.

## 5. Human Review Center
- `GET /api/v1/reviews/queue` — List flagged conversations (`VIOLATION` or `REVIEW_REQUIRED`; pass `include_resolved=true` to include resolved items).
- `GET /api/v1/reviews/history` — Chronological log of all reviewer actions.
- `POST /api/v1/reviews/{conversation_id}` — Submit human review (`CONFIRM_VIOLATION`, `REJECT_VIOLATION`, `MARK_SAFE`, `ESCALATE`) with mandatory `reviewer_name` and `comments`.

## 6. Analytics & Audit Logs
- `GET /api/v1/analytics/overview` — Dashboard KPIs, decision distribution, category-wise & severity-wise violations, detector breakdown, risk histogram, and agent counts.
- `GET /api/v1/audit/logs` — Query immutable audit logs filtered by `event_type` and `conversation_id`.
