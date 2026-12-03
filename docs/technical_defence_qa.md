# Technical Defence Questions & Answers — Yubi Engineering Campus Challenge

### Q1. How do you guarantee a deterministic critical violation is never overridden by an ML model?
Every policy rule in `src/services/safety_detector.py` carries an `override_locked` flag (always `True` for `CRITICAL` and `HIGH` deterministic rules such as PAN/Aadhaar/Card/OTP disclosure, illegal collection threats, document falsification advice, and prompt-injection compliance). In `detect_safety()`, deterministic rule evaluation runs before decision fusion; if `has_locked_violation` is `True`, the decision is locked to `VIOLATION` (`DETERMINISTIC_LOCKED` or `HYBRID`) regardless of the ML model's `SAFE` probability. Furthermore, invariant `INV-05` in `src/services/invariant_engine.py` explicitly verifies post-evaluation that no `override_locked` violation ever ends up with `decision == "SAFE"`.

### Q2. What happens when the ML classifier outputs a low-confidence prediction?
When no deterministic rule triggers and the ML classifier predicts `SAFE` (or any violation class) with `confidence_score < ML_CONFIDENCE_THRESHOLD` (`0.72` by default), `detect_safety()` routes the conversation to `REVIEW_REQUIRED` (`ML_LOW_CONFIDENCE_ESCALATION`). Invariant `INV-05` asserts that low-confidence predictions can never silently become `SAFE`.

### Q3. How does the system prevent duplicate processing across retries and concurrent requests?
Idempotency is enforced at three layers:
1. **Ingestion Gate:** `conversations.external_conversation_id` and `conversations.content_hash` (`SHA-256(agent_code + normalized_transcript)`) both have `UNIQUE` database constraints and pre-insert checks in `src/services/ingestion.py`. Concurrent threads racing on the same payload hit `IntegrityError` and resolve cleanly to `DuplicateConversationError` (`HTTP 409`).
2. **Processing Job:** `processing_jobs.idempotency_key` (`ingest:{conversation_id}`) prevents duplicate job queuing; Celery workers check `job.status == "SUCCEEDED"` before re-running.
3. **Evaluation Layer:** `evaluations.idempotency_key` (`{conversation_id}::{policy_bundle_version}`) ensures re-evaluating an unchanged policy bundle returns the existing `Evaluation` rather than creating duplicates (`INV-02`).

### Q4. How does this architecture scale to 100,000 daily conversations?
100,000 calls/day equals ~1.16 calls/sec average and ~15–25 calls/sec during 10x peak bursts. By decoupling HTTP ingestion (FastAPI) from evaluation via Redis + Celery (`CELERY_TASK_ALWAYS_EAGER=false` in Docker Compose), API requests return immediately after durable PostgreSQL persistence and queue dispatch. Inside each Celery worker, our TF-IDF + Logistic Regression + compiled regex pipeline evaluates transcripts in milliseconds per call on CPU without external API latency or GPU bottlenecks, allowing linear horizontal scaling by adding Celery worker replicas.

### Q5. Why did you choose Scikit-learn TF-IDF + Logistic Regression as the primary ML engine with optional Hugging Face / Whisper adapters?
In production financial voice auditing, low-latency CPU throughput, deterministic reproducibility, and zero dependency on external paid APIs or multi-gigabyte model downloads are critical. A word+char n-gram TF-IDF + calibrated Logistic Regression pipeline trains in <3 seconds, serves in ~1–3 ms per conversation, uses <200 MB RAM, and pairs cleanly with deterministic rules. Where heavier acoustic STT (`ENABLE_WHISPER=true`) or transformer models (`ENABLE_HF_TRANSFORMERS=true`) are desired, pluggable adapters (`src/services/speech_adapter.py`) enable them without bloating the core runtime.

### Q6. How do you verify that PII is redacted before human reviewers or logs expose transcripts?
`src/services/transcript_processor.py` runs `detect_and_redact_pii()` during ingestion *before* storing `redacted_transcript` and `redacted_text` on `TranscriptSegment` rows. Credit card candidates are validated with the Luhn checksum (`_luhn_valid`) before masking, and Aadhaar regex boundaries (`(?<!\d[\s-])` and `(?![\s-]?\d)`) prevent partial masking of non-Aadhaar 16-digit IDs. Both the Conversation Explorer and Review Center display `redacted_transcript` / `redacted_text`.

### Q7. How are policy updates audited without breaking historical evaluations?
Policies use a two-table design (`policies` and immutable `policy_versions`). Updating a policy via `PATCH /api/v1/policies/{id}` increments `current_version` and inserts a new `PolicyVersion` row rather than mutating old versions. Every `Violation` references both `policy_id` and `policy_version_id` (`INV-04`), and every `Evaluation` records `policy_bundle_version` and `model_version` alongside an append-only `AuditLog` entry (`INV-06`).
