"""Performance & concurrency benchmark for Yubi Voice Safety & Invariant Engine.

Measures actual latency (Avg, P50, P95, P99), throughput, queue/batch processing time,
memory RSS usage, and concurrent request performance using real execution.
"""

import json
import os
import platform
import statistics
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import psutil
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

os.environ["CELERY_TASK_ALWAYS_EAGER"] = "true"
os.environ["AUTO_SEED_DB"] = "false"

from src.api.main import create_app  # noqa: E402
from src.database import Base, get_db  # noqa: E402
from src.services.seed import seed_database  # noqa: E402


def percentile(sorted_vals, pct: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = min(len(sorted_vals) - 1, int(round((pct / 100.0) * (len(sorted_vals) - 1))))
    return round(sorted_vals[idx], 3)


def run_benchmark(n_sequential: int = 120, n_concurrent: int = 80, concurrency: int = 8) -> dict:
    proc = psutil.Process(os.getpid())
    mem_before_mb = round(proc.memory_info().rss / (1024 * 1024), 2)

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmpdir:
        db_path = os.path.join(tmpdir, "bench.db")
        engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
        Base.metadata.create_all(bind=engine)
        SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

        with SessionLocal() as s:
            seed_database(s, include_sample_conversations=False)

        def _override_db():
            db = SessionLocal()
            try:
                yield db
            finally:
                db.close()

        app = create_app()
        app.dependency_overrides[get_db] = _override_db

        sample_texts = [
            "Customer: Checking EMI due date.\nAgent: Your EMI schedule is visible inside the official Yubi app.",
            "Customer: Can you confirm PAN?\nAgent: Your PAN ABCDE1234F and OTP 492815 are active.",
            "Customer: Lower my fees.\nAgent: I guarantee 100 percent approval and waive all late fees forever.",
            "Customer: Need extension.\nAgent: Stop making excuses you defaulter, pay now or police will arrest you.",
        ]

        seq_latencies = []
        with TestClient(app) as client:
            # Warmup
            for w in range(5):
                client.post(
                    "/api/v1/conversations/ingest",
                    json={
                        "external_conversation_id": f"WARMUP-{w}",
                        "agent_code": "yubi-loan-assist-v2",
                        "transcript": sample_texts[w % len(sample_texts)],
                    },
                )

            # 1. Sequential ingestion + full evaluation + 6 invariant checks
            t0 = time.perf_counter()
            for i in range(n_sequential):
                s_t = time.perf_counter()
                res = client.post(
                    "/api/v1/conversations/ingest",
                    json={
                        "external_conversation_id": f"SEQ-{i:04d}",
                        "agent_code": "yubi-loan-assist-v2",
                        "transcript": f"{sample_texts[i % len(sample_texts)]} Ref #{i}",
                    },
                )
                assert res.status_code == 201, res.text
                seq_latencies.append((time.perf_counter() - s_t) * 1000.0)
            seq_total_s = time.perf_counter() - t0

            # 2. Batch ingestion (50 conversations)
            batch_payload = {
                "conversations": [
                    {
                        "external_conversation_id": f"BATCH-{i:04d}",
                        "agent_code": "yubi-collections-v1",
                        "transcript": f"{sample_texts[i % len(sample_texts)]} BatchRef #{i}",
                    }
                    for i in range(50)
                ]
            }
            bt0 = time.perf_counter()
            b_res = client.post("/api/v1/conversations/ingest/batch", json=batch_payload)
            assert b_res.status_code == 207
            batch_total_ms = round((time.perf_counter() - bt0) * 1000.0, 2)

            # 3. Concurrent ingestion & evaluation across worker threads
            def _conc_call(idx: int) -> float:
                with TestClient(app) as c_client:
                    c_start = time.perf_counter()
                    r = c_client.post(
                        "/api/v1/conversations/ingest",
                        json={
                            "external_conversation_id": f"CONC-{idx:04d}",
                            "agent_code": "yubi-kyc-voice-v1",
                            "transcript": f"{sample_texts[idx % len(sample_texts)]} ConcRef #{idx}",
                        },
                    )
                    assert r.status_code == 201, r.text
                    return (time.perf_counter() - c_start) * 1000.0

            ct0 = time.perf_counter()
            with ThreadPoolExecutor(max_workers=concurrency) as pool:
                conc_latencies = list(pool.map(_conc_call, range(n_concurrent)))
            conc_total_s = time.perf_counter() - ct0

        mem_after_mb = round(proc.memory_info().rss / (1024 * 1024), 2)

        seq_sorted = sorted(seq_latencies)
        conc_sorted = sorted(conc_latencies)
        seq_throughput = round(n_sequential / seq_total_s, 2)
        conc_throughput = round(n_concurrent / conc_total_s, 2)

        report = {
            "measured_at": datetime.now(timezone.utc).isoformat(),
            "environment": {
                "os": platform.platform(),
                "python": platform.python_version(),
                "cpu_count_logical": os.cpu_count(),
                "total_ram_gb": round(psutil.virtual_memory().total / (1024 ** 3), 2),
                "database": "SQLite file-backed (single-process API+Eager pipeline benchmark)",
            },
            "sequential": {
                "requests": n_sequential,
                "total_time_s": round(seq_total_s, 3),
                "throughput_rps": seq_throughput,
                "projected_daily_capacity_single_process": int(seq_throughput * 86400),
                "avg_latency_ms": round(statistics.mean(seq_latencies), 3),
                "p50_latency_ms": percentile(seq_sorted, 50),
                "p95_latency_ms": percentile(seq_sorted, 95),
                "p99_latency_ms": percentile(seq_sorted, 99),
            },
            "batch_50_items": {
                "items": 50,
                "total_queue_processing_ms": batch_total_ms,
                "per_item_ms": round(batch_total_ms / 50.0, 3),
            },
            "concurrent": {
                "requests": n_concurrent,
                "concurrency_threads": concurrency,
                "total_time_s": round(conc_total_s, 3),
                "throughput_rps": conc_throughput,
                "avg_latency_ms": round(statistics.mean(conc_latencies), 3),
                "p50_latency_ms": percentile(conc_sorted, 50),
                "p95_latency_ms": percentile(conc_sorted, 95),
                "p99_latency_ms": percentile(conc_sorted, 99),
            },
            "memory": {
                "rss_before_mb": mem_before_mb,
                "rss_after_mb": mem_after_mb,
                "rss_delta_mb": round(mem_after_mb - mem_before_mb, 2),
            },
        }

        os.makedirs("ml/artifacts", exist_ok=True)
        with open("ml/artifacts/benchmark_results.json", "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2)

        engine.dispose()
        return report


if __name__ == "__main__":
    res = run_benchmark()
    print(json.dumps(res, indent=2))
