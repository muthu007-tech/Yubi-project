from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from src.database import Base
from src.models import Conversation, ProcessingJob
from src.services.ingestion import DuplicateConversationError, ingest_conversation
from src.services.seed import seed_database
from src.workers import tasks


def test_concurrent_duplicate_submissions_allow_exactly_one(tmp_path):
    db_file = tmp_path / "concurrent.db"
    engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    with Session() as s:
        seed_database(s, include_sample_conversations=False)

    def _worker(_idx: int) -> str:
        with Session() as s:
            try:
                ingest_conversation(
                    s,
                    external_conversation_id="CONC-DUP-001",
                    agent_code="yubi-loan-assist-v2",
                    transcript="Customer: Hi\nAgent: Thank you for calling Yubi Support.",
                )
                return "CREATED"
            except DuplicateConversationError:
                return "DUPLICATE"
            except Exception as exc:
                return f"ERR:{exc}"

    with ThreadPoolExecutor(max_workers=6) as pool:
        outcomes = list(pool.map(_worker, range(6)))

    assert outcomes.count("CREATED") == 1
    assert outcomes.count("DUPLICATE") == 5

    with Session() as s:
        assert s.query(Conversation).filter(Conversation.external_conversation_id == "CONC-DUP-001").count() == 1


def test_worker_failure_retry_and_recovery(tmp_path):
    db_file = tmp_path / "worker_recovery.db"
    engine = create_engine(
        f"sqlite:///{db_file}",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    with TestingSession() as s:
        seed_database(s, include_sample_conversations=False)
        conv, job = ingest_conversation(
            s,
            external_conversation_id="REC-001",
            agent_code="yubi-loan-assist-v2",
            transcript="Customer: Status?\nAgent: Your application is under underwriting review.",
        )
        conv_id, job_id = conv.id, job.id

    call_count = {"n": 0}
    from src.services.evaluation_pipeline import evaluate_conversation as real_eval

    def flaky_eval(db, cid, actor="celery_worker"):
        call_count["n"] += 1
        if call_count["n"] == 1:
            raise RuntimeError("Simulated transient DB/Redis timeout")
        return real_eval(db, cid, actor=actor)

    with patch.object(tasks, "SessionLocal", TestingSession), patch.object(
        tasks, "evaluate_conversation", side_effect=flaky_eval
    ):
        # First attempt fails and enters RETRYING; in eager mode Celery re-raises or retries
        try:
            tasks.process_conversation_task.apply(args=[conv_id, job_id]).get()
        except Exception:
            pass

        with TestingSession() as s:
            job_mid = s.query(ProcessingJob).filter(ProcessingJob.id == job_id).first()
            # Either retried and succeeded already, or marked RETRYING awaiting retry
            if job_mid.status != "SUCCEEDED":
                assert job_mid.status in {"RETRYING", "FAILED"}
                res = tasks.process_conversation_task.apply(args=[conv_id, job_id]).get()
                assert res["status"] == "SUCCEEDED"

        with TestingSession() as s:
            job_final = s.query(ProcessingJob).filter(ProcessingJob.id == job_id).first()
            assert job_final.status == "SUCCEEDED"
