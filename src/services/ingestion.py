import hashlib
from typing import Any, Dict, Optional, Tuple
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from src.models import Agent, Conversation, ProcessingJob, TranscriptSegment
from src.services.audit_service import record_audit_event
from src.services.transcript_processor import process_transcript


class DuplicateConversationError(Exception):
    def __init__(self, message: str, existing_id: str):
        super().__init__(message)
        self.existing_id = existing_id


def compute_content_hash(agent_code: str, normalized_transcript: str) -> str:
    payload = f"{agent_code.strip().lower()}::{normalized_transcript.strip()}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def get_or_create_agent(db: Session, agent_code: str) -> Agent:
    clean_code = agent_code.strip()
    agent = db.query(Agent).filter(Agent.agent_code == clean_code).first()
    if agent:
        return agent
    agent = Agent(
        agent_code=clean_code,
        name=clean_code.replace("-", " ").replace("_", " ").title(),
        domain="financial_services",
        version="1.0.0",
        is_active=True,
    )
    db.add(agent)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        agent = db.query(Agent).filter(Agent.agent_code == clean_code).first()
        if not agent:
            raise
    return agent


def ingest_conversation(
    db: Session,
    *,
    external_conversation_id: str,
    agent_code: str,
    transcript: str,
    source_type: str = "text",
    metadata: Optional[Dict[str, Any]] = None,
    audio_filename: Optional[str] = None,
    audio_duration_sec: Optional[float] = None,
    actor: str = "ingestion_api",
) -> Tuple[Conversation, ProcessingJob]:
    ext_id = (external_conversation_id or "").strip()
    if not ext_id:
        raise ValueError("external_conversation_id must not be empty")
    if not agent_code or not agent_code.strip():
        raise ValueError("agent_code must not be empty")
    if not transcript or not transcript.strip():
        raise ValueError("Transcript must not be empty")

    processed = process_transcript(transcript)
    if not processed.segments:
        raise ValueError("Transcript contains no valid utterances after normalization")

    content_hash = compute_content_hash(agent_code, processed.normalized_transcript)

    existing_by_ext = (
        db.query(Conversation).filter(Conversation.external_conversation_id == ext_id).first()
    )
    if existing_by_ext:
        raise DuplicateConversationError(
            f"Duplicate external_conversation_id '{ext_id}'",
            existing_id=existing_by_ext.id,
        )

    existing_by_hash = db.query(Conversation).filter(Conversation.content_hash == content_hash).first()
    if existing_by_hash:
        raise DuplicateConversationError(
            f"Duplicate conversation content detected (matches {existing_by_hash.external_conversation_id})",
            existing_id=existing_by_hash.id,
        )

    agent = get_or_create_agent(db, agent_code)

    conversation = Conversation(
        external_conversation_id=ext_id,
        content_hash=content_hash,
        agent_id=agent.id,
        source_type=source_type,
        raw_transcript=transcript,
        normalized_transcript=processed.normalized_transcript,
        redacted_transcript=processed.redacted_transcript,
        pii_detected_count=processed.pii_detected_count,
        pii_types_json=processed.pii_types,
        audio_filename=audio_filename,
        audio_duration_sec=audio_duration_sec,
        metadata_json=metadata or {},
        status="INGESTED",
    )
    db.add(conversation)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        existing = (
            db.query(Conversation)
            .filter(
                (Conversation.external_conversation_id == ext_id)
                | (Conversation.content_hash == content_hash)
            )
            .first()
        )
        if existing:
            raise DuplicateConversationError(
                f"Concurrent duplicate submission prevented for '{ext_id}'",
                existing_id=existing.id,
            ) from exc
        raise

    for seg in processed.segments:
        db.add(
            TranscriptSegment(
                conversation_id=conversation.id,
                segment_index=seg.segment_index,
                speaker=seg.speaker,
                raw_text=seg.raw_text,
                normalized_text=seg.normalized_text,
                redacted_text=seg.redacted_text,
                pii_entities_json=seg.pii_entities,
                start_offset=seg.start_offset,
                end_offset=seg.end_offset,
            )
        )

    job = ProcessingJob(
        conversation_id=conversation.id,
        idempotency_key=f"ingest:{conversation.id}",
        status="QUEUED",
        attempts=0,
        max_retries=3,
    )
    db.add(job)
    db.flush()

    record_audit_event(
        db,
        event_type="CONVERSATION_INGESTED",
        actor=actor,
        conversation_id=conversation.id,
        details={
            "external_conversation_id": ext_id,
            "agent_code": agent.agent_code,
            "source_type": source_type,
            "segment_count": len(processed.segments),
            "pii_detected_count": processed.pii_detected_count,
            "pii_types": processed.pii_types,
        },
    )
    db.commit()
    db.refresh(conversation)
    db.refresh(job)
    return conversation, job
