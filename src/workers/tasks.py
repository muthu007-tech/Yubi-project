from datetime import datetime, timezone
from typing import List
from celery.exceptions import MaxRetriesExceededError

from src.database import SessionLocal
from src.models import Conversation, ProcessingJob
from src.services.audit_service import record_audit_event
from src.services.evaluation_pipeline import evaluate_conversation
from src.workers.celery_app import celery_app


@celery_app.task(
    bind=True,
    name="src.workers.tasks.process_conversation_task",
    max_retries=3,
    default_retry_delay=2,
)
def process_conversation_task(self, conversation_id: str, job_id: str | None = None) -> dict:
    db = SessionLocal()
    start_dt = datetime.now(timezone.utc)
    job = None
    try:
        if job_id:
            job = db.query(ProcessingJob).filter(ProcessingJob.id == job_id).first()
        if not job:
            job = (
                db.query(ProcessingJob)
                .filter(ProcessingJob.conversation_id == conversation_id)
                .order_by(ProcessingJob.queued_at.desc())
                .first()
            )

        if job:
            if job.status == "SUCCEEDED":
                return {"status": "ALREADY_SUCCEEDED", "conversation_id": conversation_id, "job_id": job.id}
            job.status = "RUNNING"
            job.attempts = (job.attempts or 0) + 1
            job.celery_task_id = getattr(self.request, "id", None) or job.celery_task_id
            job.started_at = start_dt
            db.commit()

        evaluation = evaluate_conversation(db, conversation_id, actor="celery_worker")
        end_dt = datetime.now(timezone.utc)

        if job:
            job.status = "SUCCEEDED"
            job.completed_at = end_dt
            job.duration_ms = round((end_dt - start_dt).total_seconds() * 1000.0, 3)
            job.error_message = None
            db.commit()

        return {
            "status": "SUCCEEDED",
            "conversation_id": conversation_id,
            "evaluation_id": evaluation.id,
            "decision": evaluation.decision,
            "risk_score": evaluation.risk_score,
        }
    except Exception as exc:
        db.rollback()
        if job_id:
            job = db.query(ProcessingJob).filter(ProcessingJob.id == job_id).first()
        if job:
            job.error_message = str(exc)
            if (job.attempts or 0) < (job.max_retries or 3):
                job.status = "RETRYING"
                record_audit_event(
                    db,
                    event_type="JOB_RETRIED",
                    actor="celery_worker",
                    conversation_id=conversation_id,
                    details={"job_id": job.id, "attempt": job.attempts, "error": str(exc)},
                )
                db.commit()
                try:
                    raise self.retry(exc=exc, countdown=2 ** (job.attempts or 1))
                except MaxRetriesExceededError:
                    pass
            job.status = "FAILED"
            job.completed_at = datetime.now(timezone.utc)
            conv = db.query(Conversation).filter(Conversation.id == conversation_id).first()
            if conv:
                conv.status = "FAILED"
            record_audit_event(
                db,
                event_type="JOB_FAILED",
                actor="celery_worker",
                conversation_id=conversation_id,
                details={"job_id": job.id, "attempts": job.attempts, "error": str(exc)},
            )
            db.commit()
        raise
    finally:
        db.close()


@celery_app.task(name="src.workers.tasks.batch_process_task")
def batch_process_task(conversation_ids: List[str]) -> dict:
    results = []
    for cid in conversation_ids:
        res = process_conversation_task(cid)
        results.append(res)
    return {"processed": len(results), "results": results}
