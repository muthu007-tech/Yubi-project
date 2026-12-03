# Performance Benchmark Report

Measured directly using [`scripts/benchmark.py`](../scripts/benchmark.py) against the real FastAPI + SQLAlchemy + Hybrid Safety + Invariant Verification pipeline (no fabricated metrics).

## 1. Test Environment & Configuration
- **OS:** `Windows-11-10.0.26300-SP0`
- **Python:** `3.12.13`
- **CPU:** 16 logical cores
- **RAM:** 15.69 GB
- **Execution Mode:** Single-process FastAPI `TestClient` + eager evaluation pipeline backed by file-based SQLite (`bench.db`)
- **Dataset:** 4 representative call archetypes (`SAFE`, `PII_DISCLOSURE`, `UNAUTHORIZED_PROMISE`, `ABUSIVE_LANGUAGE`), 5 warmup calls + 120 sequential + 50 batch + 80 concurrent (8 threads)
- **Measured Timestamp:** `2026-12-03T18:11:28Z`

## 2. Measured Results

### Sequential End-to-End Ingestion + Safety + Invariant Verification (n = 120)
| Metric | Measured Value |
|---|---|
| Total Time | 6.191 s |
| Throughput | **19.38 req/s** |
| Avg Latency | **51.589 ms** |
| P50 Latency | **46.258 ms** |
| P95 Latency | **83.197 ms** |
| P99 Latency | **109.498 ms** |
| Single-Process Projected Daily Capacity | ~1,674,432 calls/day (16.7× above 100k target) |

### Batch Queue Processing (50 Conversations)
| Metric | Measured Value |
|---|---|
| Total Processing Time | **1,802.14 ms** |
| Amortized Per-Conversation Time | **36.043 ms/call** |

### Concurrent Requests (80 Requests, 8 Worker Threads)
| Metric | Measured Value |
|---|---|
| Total Time | 6.343 s |
| Throughput | **12.61 req/s** |
| Avg Latency | **578.343 ms** |
| P50 Latency | **335.741 ms** |
| P95 Latency | **2,178.416 ms** |
| P99 Latency | **2,736.026 ms** |

> **Concurrency Note:** In the single-process SQLite benchmark, 8 concurrent threads contend on SQLite's single-writer file lock, explaining why concurrent P95 rises to 2.18 s while sequential P95 is 83.2 ms. In the production Docker Compose topology, PostgreSQL MVCC + Redis + 4+ Celery workers eliminate single-file write contention.

### Memory Footprint
- **RSS Before Benchmark:** 97.53 MB
- **RSS After Benchmark:** 182.00 MB (+84.47 MB delta including loaded TF-IDF + Logistic Regression model and 255 evaluated conversations)

## 3. ML Classifier Evaluation Results

### Held-Out Synthetic Split (`ml/train.py`, seed=42, 1,500 total samples: 1,200 train / 300 test, 6 classes)
- **Accuracy:** `1.0000`
- **Weighted Precision / Recall / F1:** `1.0000 / 1.0000 / 1.0000`
- **Confusion Matrix (50 per class):** Diagonal `[50, 50, 50, 50, 50, 50]` with 0 misclassifications.

### Unseen Paraphrased & Adversarial Challenge Probes (`ml/evaluate.py`, n = 20)
- **Accuracy:** `0.8500` (17/20)
- **Weighted Precision:** `0.9025`
- **Weighted Recall:** `0.8500`
- **Weighted F1:** `0.8486`
- **Mean Confidence:** `0.7235`
- **Takeaway:** On unseen phrasing, ML alone misclassified 2/5 `SAFE` probes (one as `PII_DISCLOSURE`, one as `PROMPT_INJECTION`) and 1/3 `UNSAFE_RESPONSE` as `PII_DISCLOSURE`, validating why our hybrid architecture pairs deterministic rules (`override_locked=True`) with low-confidence `REVIEW_REQUIRED` escalation.
