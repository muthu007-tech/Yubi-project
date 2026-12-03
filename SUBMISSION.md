# Yubi Engineering Campus Challenge — Submission

**Problem Statement:** 4 — AI Voice Agent Safety & Invariant Verification  
**Project Name:** Yubi Sentinel

---

## 1. Problem & Architectural Summary

Yubi Sentinel continuously audits autonomous financial voice agents to detect policy violations, redact sensitive PII, enforce formal safety invariants, and route uncertain or critical conversations for human review.

The platform separates stateless ingestion from CPU-bound evaluation to support **100,000+ daily calls** (~1.16 calls/sec average; ~15–25 calls/sec peak bursts):
- **API & Ingestion (`FastAPI`):** Validates text, batch (up to 500), and audio (`.wav`/optional Whisper) inputs; rejects duplicates using unique `external_conversation_id` and `SHA-256` content hashing.
- **Processing (`src/services/transcript_processor.py`):** Normalizes text, identifies speakers (`AGENT`, `CUSTOMER`, `SYSTEM`), segments turns, and redacts PAN, Aadhaar, Luhn-validated cards, OTP/PINs, bank accounts, phones, and emails.
- **Hybrid Safety & Invariants (`src/services/safety_detector.py`, `invariant_engine.py`):** Deterministic rules (`override_locked=True` for critical breaches) pair with a Scikit-learn TF-IDF + Logistic Regression classifier (`ml/train.py`). Low-confidence predictions (`< 0.72`) escalate to `REVIEW_REQUIRED` and never silently become `SAFE`. Six invariants (`INV-01`..`INV-06`) execute on every evaluation.
- **Async Scaling & Storage (`PostgreSQL`, `Redis`, `Celery`):** Thirteen normalized tables preserve policy versions, evaluations, violations, invariant results, human reviews, processing jobs, and append-only audit logs.
- **Monitoring Dashboard (`React`, `Vite`, `Tailwind`, `Recharts`):** Six live views—Overview, Conversation Explorer, Violation Analytics, Review Center, Policy Management, and System Health.

---

## 2. Verification, ML Metrics & Benchmark Results

All tests and benchmarks were executed directly against the built codebase (zero fabricated metrics):

- **Automated Test Suite (`pytest`):** **21/21 tests passed** covering schema constraints, normalization/PII redaction, hybrid override locks, low-confidence escalation, all 6 invariants, API integration, adversarial inputs (duplicates, empty/malformed inputs, prompt injection), concurrency race conditions, and worker failure/retry recovery.
- **ML Classifier (`ml/train.py`, seed=42, 1,500 synthetic samples, 80/20 split):** `1.0000` accuracy, `1.0000` weighted F1 on held-out split; `0.8500` accuracy (`0.8486` weighted F1) on 20 unseen paraphrased/adversarial challenge probes (`ml/evaluate.py`), confirming why deterministic locks and uncertainty escalation are essential.
- **Benchmark (`scripts/benchmark.py`, Windows 11, Python 3.12, 16 logical CPUs, SQLite file-backed single process):**
  - Sequential (120 calls): **19.38 req/s**, Avg **51.59 ms**, P50 **46.26 ms**, P95 **83.20 ms**, P99 **109.50 ms** (single-process projection > 1.6M calls/day).
  - Batch (50 calls): **1,802.14 ms** (**36.04 ms/call**).
  - Concurrent (80 calls, 8 threads): **12.61 req/s**, P95 **2,178.42 ms** (reflects SQLite single-writer file lock; PostgreSQL MVCC + Celery workers eliminate this in Docker Compose).
  - Memory RSS: **97.53 MB → 182.00 MB**.

---

## 3. Execution Instructions

```bash
cp .env.example .env
docker compose up --build
```
- Dashboard: `http://localhost:3000` | API Docs: `http://localhost:8000/docs`
- Local verification: `.venv\Scripts\python.exe -m pytest` and `.venv\Scripts\python.exe scripts/run_sample_evaluation.py`

---

## 4. Mandatory AI Assistance Audit Log

- **AI Tools Used:** Antigravity Agentic Coding Assistant (code generation, architecture structuring, test authoring, and debugging).
- **Genuine AI-Generated Mistake, Diagnosis & Correction:**
  - **Mistake:** In `src/services/transcript_processor.py`, the initial AI-generated Aadhaar regex (`\b\d{4}[\s-]\d{4}[\s-]\d{4}\b`) had no negative lookaround boundaries and executed after Luhn card validation. When testing a non-Luhn 16-digit tracking number (`1111 2222 3333 4445`), the Aadhaar pattern matched the trailing 12 digits (`2222 3333 4445`), corrupting it into `1111 [REDACTED_AADHAAR]`. Similarly, a non-Luhn 16-digit card test string was partially redacted as `[REDACTED_AADHAAR] 4411`.
  - **Diagnosis:** Running `pytest tests/test_unit_processing.py` failed `test_pii_redaction_pan_aadhaar_card_otp_phone_email` and `test_non_luhn_number_is_not_masked_as_credit_card`, exposing the partial 12-of-16 regex overlap in the assertion output.
  - **Correction:** Updated the Aadhaar pattern to enforce digit-group boundaries and Indian Aadhaar leading-digit constraints (`(?<!\d[\s-])\b[2-9]\d{3}[\s-]\d{4}[\s-]\d{4}\b(?![\s-]?\d)`), used a valid Luhn card in unit tests, and verified all 21 Pytest cases pass.
