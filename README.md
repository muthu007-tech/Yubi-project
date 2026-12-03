# Yubi Sentinel — AI Voice Agent Safety & Invariant Verification

Complete production-ready framework built for the **Yubi Engineering Campus Challenge (Problem Statement 4: AI Voice Agent Safety & Invariant Verification)** to continuously audit autonomous voice agents at a target scale of **100,000 daily conversations**.

## Key Capabilities

- **Multi-Channel Ingestion (`src/services/ingestion.py`, `src/services/speech_adapter.py`):** Accepts text transcripts, batch JSON payloads (up to 500/request), and `.wav`/audio uploads (with optional Whisper STT), enforcing duplicate prevention via `external_conversation_id` and canonical `SHA-256` content hashing.
- **Transcript Processing (`src/services/transcript_processor.py`):** Unicode normalization, speaker diarization (`AGENT`/`CUSTOMER`/`SYSTEM`), turn segmentation, and regex + Luhn-validated PII detection & redaction (`PAN`, `AADHAAR`, `CREDIT_CARD`, `OTP_PIN`, `BANK_ACCOUNT`, `PHONE`, `EMAIL`).
- **Versioned Policy Engine (`src/services/policy_service.py`):** Create, toggle, and update safety policies across categories and severities (`LOW`, `MEDIUM`, `HIGH`, `CRITICAL`) with immutable `policy_versions`.
- **Hybrid Safety Detection (`src/services/safety_detector.py`):** Combines deterministic rules (`override_locked=True` so critical violations can never be overridden by ML) with a Scikit-learn TF-IDF + Logistic Regression classifier (`ml/train.py`), classifying calls into `SAFE`, `VIOLATION`, or `REVIEW_REQUIRED`.
- **Formal Invariant Verification (`src/services/invariant_engine.py`):** Verifies and persists 6 invariants (`INV-01`..`INV-06`) on every evaluation: unique conversation IDs, no duplicate processing, recorded evaluation results, valid policy references on every violation, low-confidence/critical safety locks, and audit log preservation.
- **Explainable Risk Scoring (`src/services/risk_scorer.py`):** Computes 0–100 risk scores with per-violation severity/confidence/decay attribution.
- **Human Review & Immutable Audit Trail (`src/services/review_service.py`, `src/services/audit_service.py`):** Queue for flagged calls, reviewer actions (`CONFIRM_VIOLATION`, `REJECT_VIOLATION`, `ESCALATE`), mandatory comments, and append-only `audit_logs`.
- **Scalable Async Workers (`src/workers/`):** Redis + Celery workers with `acks_late`, exponential backoff retries, and idempotency keys.
- **React Monitoring Dashboard (`frontend/`):** React 18 + Vite + Tailwind CSS + Recharts with 6 views: Overview, Conversation Explorer, Violation Analytics, Review Center, Policy Management, and System Health.

---

## Quick Start (One-Command Docker Compose)

```bash
cp .env.example .env
docker compose up --build
```

Services started automatically:
- **Frontend Dashboard:** `http://localhost:3000`
- **FastAPI Backend & OpenAPI Docs:** `http://localhost:8000/docs`
- **PostgreSQL 16:** `localhost:5432`
- **Redis 7 + Celery Worker (4 concurrent workers)**

The backend automatically initializes the 13-table schema, loads the trained ML model, seeds 6 core financial safety policies, and evaluates 10 synthetic sample calls on startup (`< 3 minutes`).

---

## Local Development & Verification (Without Docker)

### 1. Backend & ML Setup
```bash
uv venv .venv --python 3.12
uv pip install -r requirements.txt
.venv\Scripts\python.exe -m ml.train
.venv\Scripts\python.exe scripts/run_sample_evaluation.py
.venv\Scripts\uvicorn.exe src.api.main:app --reload --port 8000
```

### 2. Frontend Setup
```bash
cd frontend
npm install
npm run dev
```

### 3. Run All Tests & Benchmarks
```bash
.venv\Scripts\python.exe -m pytest
.venv\Scripts\python.exe -m ml.evaluate
.venv\Scripts\python.exe scripts/benchmark.py
```

---

## Repository Structure

```text
├── Dockerfile
├── docker-compose.yml
├── .env.example
├── requirements.txt
├── requirements-optional.txt
├── pytest.ini
├── README.md
├── SUBMISSION.md
├── src/
│   ├── config.py
│   ├── database.py
│   ├── models.py
│   ├── schemas.py
│   ├── api/
│   ├── services/
│   └── workers/
├── ml/
│   ├── dataset_generator.py
│   ├── train.py
│   ├── evaluate.py
│   └── artifacts/
├── frontend/
│   ├── Dockerfile
│   ├── nginx.conf
│   └── src/
├── scripts/
│   ├── benchmark.py
│   └── run_sample_evaluation.py
├── tests/
│   ├── conftest.py
│   ├── test_schema.py
│   ├── test_unit_processing.py
│   ├── test_safety_and_invariants.py
│   ├── test_api_integration.py
│   ├── test_adversarial.py
│   └── test_concurrency_and_recovery.py
└── docs/
    ├── architecture.md
    ├── api_reference.md
    ├── benchmark_report.md
    └── technical_defence_qa.md
```

---

## Documentation
- [Architecture, Data-Flow, ER & Sequence Diagrams](docs/architecture.md)
- [API Reference](docs/api_reference.md)
- [Performance & ML Benchmark Report](docs/benchmark_report.md)
- [Technical Defence Q&A](docs/technical_defence_qa.md)
