import json
import os
import psutil
import redis
from fastapi import APIRouter, Depends
from sqlalchemy import func, text
from sqlalchemy.orm import Session

from src.config import get_settings
from src.database import get_db
from src.models import Evaluation, InvariantResult, ProcessingJob
from src.workers.celery_app import celery_app

router = APIRouter(tags=["System Health"])


@router.get("/health")
def liveness_check():
    return {"status": "ok", "service": "yubi-voice-safety-api"}


@router.get("/api/v1/system/health")
def system_health(db: Session = Depends(get_db)):
    settings = get_settings()

    # 1. Database check
    db_status = "healthy"
    try:
        db.execute(text("SELECT 1"))
    except Exception as exc:
        db_status = f"unhealthy: {exc}"

    # 2. Redis & queue depth check
    redis_status = "unavailable"
    queue_depth = 0
    if not settings.celery_task_always_eager:
        try:
            r = redis.Redis.from_url(settings.redis_url, socket_connect_timeout=0.5, socket_timeout=0.5)
            r.ping()
            redis_status = "healthy"
            queue_depth = int(r.llen("celery") or 0)
        except Exception as exc:
            redis_status = f"degraded: {exc}"
    else:
        redis_status = "eager_inline_mode"

    # 3. Celery workers check
    workers = []
    if not settings.celery_task_always_eager:
        try:
            insp = celery_app.control.inspect(timeout=0.5)
            ping_res = insp.ping() or {}
            workers = [{"name": k, "status": "online"} for k in ping_res.keys()]
        except Exception:
            workers = []
    else:
        workers = [{"name": "inline-eager-worker", "status": "online"}]

    # 4. Job statistics
    job_rows = db.query(ProcessingJob.status, func.count(ProcessingJob.id)).group_by(ProcessingJob.status).all()
    job_counts = {status: count for status, count in job_rows}

    # 5. Evaluation latency & invariant pass rate
    latencies = [row[0] for row in db.query(Evaluation.latency_ms).order_by(Evaluation.evaluated_at.desc()).limit(500).all()]
    avg_latency_ms = round(sum(latencies) / len(latencies), 3) if latencies else 0.0
    p95_latency_ms = 0.0
    if latencies:
        sorted_lat = sorted(latencies)
        idx = min(len(sorted_lat) - 1, int(0.95 * len(sorted_lat)))
        p95_latency_ms = round(sorted_lat[idx], 3)

    total_inv = db.query(InvariantResult).count()
    passed_inv = db.query(InvariantResult).filter(InvariantResult.passed.is_(True)).count()
    inv_pass_rate = round((passed_inv / total_inv) * 100.0, 2) if total_inv else 100.0

    # 6. Process memory
    proc = psutil.Process(os.getpid())
    rss_mb = round(proc.memory_info().rss / (1024 * 1024), 2)

    # 7. ML model metrics snapshot
    ml_metrics = {}
    if os.path.exists(settings.metrics_path):
        try:
            with open(settings.metrics_path, "r", encoding="utf-8") as f:
                raw_m = json.load(f)
                ml_metrics = {
                    "model_version": raw_m.get("model_version"),
                    "accuracy": raw_m.get("accuracy"),
                    "weighted_f1": raw_m.get("weighted_f1"),
                    "dataset_total": raw_m.get("dataset_total"),
                    "test_size": raw_m.get("test_size"),
                }
        except Exception:
            ml_metrics = {}

    return {
        "status": "healthy" if db_status == "healthy" else "degraded",
        "database": db_status,
        "redis": redis_status,
        "queue_depth": queue_depth,
        "workers": workers,
        "worker_count": len(workers),
        "jobs": {
            "queued": job_counts.get("QUEUED", 0),
            "running": job_counts.get("RUNNING", 0),
            "succeeded": job_counts.get("SUCCEEDED", 0),
            "retrying": job_counts.get("RETRYING", 0),
            "failed": job_counts.get("FAILED", 0),
        },
        "performance": {
            "avg_latency_ms": avg_latency_ms,
            "p95_latency_ms": p95_latency_ms,
            "sample_size": len(latencies),
            "memory_rss_mb": rss_mb,
            "daily_capacity_target": 100000,
        },
        "invariants": {
            "total_checks": total_inv,
            "passed_checks": passed_inv,
            "pass_rate_pct": inv_pass_rate,
        },
        "ml_model": ml_metrics,
    }
