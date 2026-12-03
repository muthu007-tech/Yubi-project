# System Architecture & Database Design

## 1. High-Level System Architecture

Designed to audit **100,000+ daily voice agent conversations** (~1.16 calls/sec average, 15–30 calls/sec peak burst) with deterministic safety guarantees, idempotent ingestion, asynchronous worker scaling, and full auditability.

```mermaid
flowchart TB
    subgraph Clients["Voice Agent Platforms & Reviewers"]
        VA["Autonomous Voice Agents\n(Audio / Transcript Streams)"]
        REV["Safety Reviewers & Admins\n(React + Tailwind Dashboard)"]
    end

    subgraph Edge["API & Ingestion Layer"]
        API["FastAPI Service\n(REST API, OpenAPI, Validation)"]
        ING["Ingestion & Dedup Gate\n(external_id + SHA-256 hash)"]
    end

    subgraph Async["Scalable Async Processing"]
        RED[("Redis\nBroker, Locks, Queue Metrics")]
        CEL["Celery Worker Pool\n(Retries, Exponential Backoff, Idempotency)"]
    end

    subgraph Pipeline["Safety & Invariant Pipeline"]
        PROC["Transcript Processor\n(Normalize, Speaker ID, PII Redaction, Segment)"]
        DET["Hybrid Safety Detector\n(Deterministic Rules + Scikit-Learn ML)"]
        RISK["Explainable Risk Scorer\n(0-100 Weighted Breakdown)"]
        INV["Invariant Verification Engine\n(INV-01 through INV-06)"]
    end

    subgraph Storage["Persistence Layer"]
        PG[("PostgreSQL\n13 Normalized Tables + Indexes")]
        AUD[("Append-Only Audit Logs\nDecisions, Versions, Reviews")]
    end

    VA -->|POST /ingest, /ingest/batch, /ingest/audio| API
    REV -->|HTTPS / JSON| API
    API --> ING
    ING -->|Persist INGESTED + Enqueue Job| PG
    ING -->|Enqueue Task| RED
    RED --> CEL
    CEL --> PROC --> DET --> RISK --> INV
    INV --> PG
    INV --> AUD
```

---

## 2. Data-Flow Diagram

```mermaid
flowchart LR
    A["Raw Input\n(Text / Batch JSON / WAV Audio)"] --> B["Speech Adapter\n(Whisper optional / WAV Metadata)"]
    B --> C["Input Validation & Dedup\n(SHA-256 + external_conversation_id)"]
    C --> D["Transcript Normalization\n& Speaker Diarization"]
    D --> E["PII Detection & Redaction\n(PAN, Aadhaar, Card, Phone, Email, OTP)"]
    E --> F["Deterministic Rule Engine\n(override_locked=True on CRITICAL)"]
    E --> G["ML Classifier\n(TF-IDF + Calibrated LogReg)"]
    F --> H["Hybrid Decision Fusion\nSAFE | VIOLATION | REVIEW_REQUIRED"]
    G --> H
    H --> I["Explainable Risk Scorer\n(Severity + Confidence + Count)"]
    I --> J["Invariant Verifier\n(6 Formal Checks)"]
    J --> K[("PostgreSQL + Audit Trail")]
```

---

## 3. Database Entity-Relationship (ER) Diagram

```mermaid
erDiagram
    ROLES ||--o{ USERS : assigns
    AGENTS ||--o{ CONVERSATIONS : handles
    CONVERSATIONS ||--o{ TRANSCRIPT_SEGMENTS : contains
    CONVERSATIONS ||--o{ EVALUATIONS : receives
    CONVERSATIONS ||--o{ PROCESSING_JOBS : tracks
    CONVERSATIONS ||--o{ REVIEW_RECORDS : reviewed_in
    POLICIES ||--o{ POLICY_VERSIONS : versions
    POLICIES ||--o{ VIOLATIONS : governs
    POLICY_VERSIONS ||--o{ VIOLATIONS : referenced_by
    EVALUATIONS ||--o{ VIOLATIONS : detects
    EVALUATIONS ||--o{ INVARIANT_RESULTS : verifies
    EVALUATIONS ||--o{ REVIEW_RECORDS : resolved_by
    USERS ||--o{ REVIEW_RECORDS : submits
    USERS ||--o{ POLICIES : authors

    CONVERSATIONS {
        string id PK
        string external_conversation_id UK
        string content_hash UK
        string agent_id FK
        string status
        int pii_detected_count
    }
    EVALUATIONS {
        string id PK
        string conversation_id FK
        string idempotency_key UK
        string decision
        float risk_score
        float confidence_score
        string model_version
    }
    VIOLATIONS {
        string id PK
        string evaluation_id FK
        string policy_id FK
        string policy_version_id FK
        string category
        string severity
        boolean override_locked
    }
    INVARIANT_RESULTS {
        string id PK
        string evaluation_id FK
        string invariant_code
        boolean passed
    }
    AUDIT_LOGS {
        string id PK
        string event_type
        string conversation_id
        string actor
        string decision
        string policy_version
        string model_version
    }
```

---

## 4. End-to-End Evaluation Sequence Diagram

```mermaid
sequenceDiagram
    autonumber
    participant Client as Voice Agent / Client
    participant API as FastAPI Gateway
    participant DB as PostgreSQL
    participant Queue as Redis + Celery
    participant Pipe as Safety & Invariant Engine
    participant Rev as Human Reviewer

    Client->>API: POST /api/v1/conversations/ingest
    API->>DB: Check external_conversation_id & content_hash
    alt Duplicate Conversation
        DB-->>API: Existing record found
        API-->>Client: 409 Conflict (Duplicate prevented)
    else New Conversation
        API->>DB: Insert Conversation + Segments + ProcessingJob (QUEUED)
        API->>DB: Write AuditLog (CONVERSATION_INGESTED)
        API->>Queue: Dispatch process_conversation_task
        API-->>Client: 202 Accepted (conversation_id, job_id)
        Queue->>Pipe: Execute worker with idempotency_key
        Pipe->>Pipe: Hybrid Rule + ML Detection + Risk Scoring
        Pipe->>Pipe: Verify Invariants INV-01..INV-06
        Pipe->>DB: Persist Evaluation, Violations, InvariantResults, AuditLog
        alt Decision is VIOLATION or REVIEW_REQUIRED
            Rev->>API: GET /api/v1/reviews/queue
            Rev->>API: POST /api/v1/reviews/{id} (CONFIRM_VIOLATION / MARK_SAFE)
            API->>DB: Insert ReviewRecord + Update Violations + Write AuditLog
        end
    end
```

---

## 5. Scaling to 100,000 Daily Conversations

- **Daily Volume:** 100,000 calls/day ≈ **1.16 calls/sec** average; assuming 10× peak traffic window, peak throughput requirement is **~12–25 calls/sec**.
- **Stateless API Tier:** FastAPI + Uvicorn workers handle non-blocking ingestion and immediately return `202 Accepted` after durable persistence and Redis enqueueing.
- **Worker Concurrency:** Celery workers with `acks_late=True`, `worker_prefetch_multiplier=4`, and exponential backoff retries decouple CPU-bound NLP/rule inference from HTTP request latency.
- **Database Performance:** B-tree indexes on `external_conversation_id`, `content_hash`, `decision`, `evaluated_at`, `(category, severity)`, and `(event_type, created_at)` keep lookup and analytics queries sub-10ms even at multi-million-row scale.
- **Idempotency:** Unique constraints on `conversations.external_conversation_id`, `conversations.content_hash`, `evaluations.idempotency_key`, and `processing_jobs.idempotency_key` guarantee zero duplicate processing across retries and concurrent workers.
