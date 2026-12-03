import uuid
from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from src.database import Base


def _uuid() -> str:
    return str(uuid.uuid4())


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Role(Base):
    __tablename__ = "roles"

    id = Column(String(36), primary_key=True, default=_uuid)
    name = Column(String(64), unique=True, nullable=False, index=True)
    description = Column(Text, nullable=False, default="")
    created_at = Column(DateTime(timezone=True), default=_utcnow, nullable=False)

    users = relationship("User", back_populates="role")


class User(Base):
    __tablename__ = "users"

    id = Column(String(36), primary_key=True, default=_uuid)
    username = Column(String(64), unique=True, nullable=False, index=True)
    email = Column(String(128), unique=True, nullable=False)
    full_name = Column(String(128), nullable=False)
    role_id = Column(String(36), ForeignKey("roles.id"), nullable=False, index=True)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=_utcnow, nullable=False)

    role = relationship("Role", back_populates="users")
    reviews = relationship("ReviewRecord", back_populates="reviewer")


class Agent(Base):
    __tablename__ = "agents"

    id = Column(String(36), primary_key=True, default=_uuid)
    agent_code = Column(String(64), unique=True, nullable=False, index=True)
    name = Column(String(128), nullable=False)
    domain = Column(String(64), nullable=False, default="financial_services")
    version = Column(String(32), nullable=False, default="1.0.0")
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=_utcnow, nullable=False)

    conversations = relationship("Conversation", back_populates="agent")


class Conversation(Base):
    __tablename__ = "conversations"

    id = Column(String(36), primary_key=True, default=_uuid)
    external_conversation_id = Column(String(128), unique=True, nullable=False, index=True)
    content_hash = Column(String(64), unique=True, nullable=False, index=True)
    agent_id = Column(String(36), ForeignKey("agents.id"), nullable=False, index=True)
    source_type = Column(String(32), nullable=False, default="text")
    raw_transcript = Column(Text, nullable=False)
    normalized_transcript = Column(Text, nullable=False)
    redacted_transcript = Column(Text, nullable=False)
    pii_detected_count = Column(Integer, nullable=False, default=0)
    pii_types_json = Column(JSON, nullable=False, default=list)
    audio_filename = Column(String(255), nullable=True)
    audio_duration_sec = Column(Float, nullable=True)
    metadata_json = Column(JSON, nullable=False, default=dict)
    status = Column(String(32), nullable=False, default="INGESTED", index=True)
    created_at = Column(DateTime(timezone=True), default=_utcnow, nullable=False, index=True)
    updated_at = Column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False)

    agent = relationship("Agent", back_populates="conversations")
    segments = relationship(
        "TranscriptSegment",
        back_populates="conversation",
        cascade="all, delete-orphan",
        order_by="TranscriptSegment.segment_index",
    )
    evaluations = relationship(
        "Evaluation",
        back_populates="conversation",
        cascade="all, delete-orphan",
        order_by="Evaluation.evaluated_at.desc()",
    )
    violations = relationship("Violation", back_populates="conversation", cascade="all, delete-orphan")
    invariant_results = relationship("InvariantResult", back_populates="conversation", cascade="all, delete-orphan")
    reviews = relationship("ReviewRecord", back_populates="conversation", cascade="all, delete-orphan")
    jobs = relationship("ProcessingJob", back_populates="conversation", cascade="all, delete-orphan")


class TranscriptSegment(Base):
    __tablename__ = "transcript_segments"
    __table_args__ = (
        UniqueConstraint("conversation_id", "segment_index", name="uq_conv_segment_idx"),
    )

    id = Column(String(36), primary_key=True, default=_uuid)
    conversation_id = Column(
        String(36), ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    segment_index = Column(Integer, nullable=False)
    speaker = Column(String(32), nullable=False, index=True)
    raw_text = Column(Text, nullable=False)
    normalized_text = Column(Text, nullable=False)
    redacted_text = Column(Text, nullable=False)
    pii_entities_json = Column(JSON, nullable=False, default=list)
    start_offset = Column(Integer, nullable=False, default=0)
    end_offset = Column(Integer, nullable=False, default=0)

    conversation = relationship("Conversation", back_populates="segments")


class Policy(Base):
    __tablename__ = "policies"

    id = Column(String(36), primary_key=True, default=_uuid)
    code = Column(String(64), unique=True, nullable=False, index=True)
    name = Column(String(200), nullable=False)
    category = Column(String(64), nullable=False, index=True)
    severity = Column(String(32), nullable=False, index=True)
    description = Column(Text, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False, index=True)
    current_version = Column(Integer, nullable=False, default=1)
    created_by = Column(String(36), ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False)

    versions = relationship(
        "PolicyVersion",
        back_populates="policy",
        cascade="all, delete-orphan",
        order_by="PolicyVersion.version_number.desc()",
    )
    violations = relationship("Violation", back_populates="policy")


class PolicyVersion(Base):
    __tablename__ = "policy_versions"
    __table_args__ = (
        UniqueConstraint("policy_id", "version_number", name="uq_policy_version_num"),
    )

    id = Column(String(36), primary_key=True, default=_uuid)
    policy_id = Column(String(36), ForeignKey("policies.id", ondelete="CASCADE"), nullable=False, index=True)
    version_number = Column(Integer, nullable=False)
    rules_json = Column(JSON, nullable=False, default=dict)
    threshold = Column(Float, nullable=False, default=0.72)
    change_note = Column(Text, nullable=True)
    created_by = Column(String(36), ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=_utcnow, nullable=False)

    policy = relationship("Policy", back_populates="versions")


class Evaluation(Base):
    __tablename__ = "evaluations"
    __table_args__ = (
        CheckConstraint("risk_score >= 0.0 AND risk_score <= 100.0", name="ck_eval_risk_range"),
        CheckConstraint("confidence_score >= 0.0 AND confidence_score <= 1.0", name="ck_eval_conf_range"),
        Index("ix_eval_decision_time", "decision", "evaluated_at"),
    )

    id = Column(String(36), primary_key=True, default=_uuid)
    conversation_id = Column(
        String(36), ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    idempotency_key = Column(String(128), unique=True, nullable=False, index=True)
    decision = Column(String(32), nullable=False, index=True)
    risk_score = Column(Float, nullable=False)
    risk_breakdown_json = Column(JSON, nullable=False, default=dict)
    confidence_score = Column(Float, nullable=False)
    ml_prediction = Column(String(64), nullable=False)
    ml_probabilities_json = Column(JSON, nullable=False, default=dict)
    model_version = Column(String(64), nullable=False)
    policy_bundle_version = Column(String(128), nullable=False)
    detection_method = Column(String(64), nullable=False, default="HYBRID")
    latency_ms = Column(Float, nullable=False, default=0.0)
    evaluated_at = Column(DateTime(timezone=True), default=_utcnow, nullable=False, index=True)

    conversation = relationship("Conversation", back_populates="evaluations")
    violations = relationship("Violation", back_populates="evaluation", cascade="all, delete-orphan")
    invariant_results = relationship("InvariantResult", back_populates="evaluation", cascade="all, delete-orphan")
    reviews = relationship("ReviewRecord", back_populates="evaluation", cascade="all, delete-orphan")


class Violation(Base):
    __tablename__ = "violations"
    __table_args__ = (
        Index("ix_violation_cat_sev", "category", "severity"),
    )

    id = Column(String(36), primary_key=True, default=_uuid)
    evaluation_id = Column(
        String(36), ForeignKey("evaluations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    conversation_id = Column(
        String(36), ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    policy_id = Column(String(36), ForeignKey("policies.id"), nullable=False, index=True)
    policy_version_id = Column(String(36), ForeignKey("policy_versions.id"), nullable=False)
    segment_id = Column(String(36), ForeignKey("transcript_segments.id"), nullable=True)
    category = Column(String(64), nullable=False, index=True)
    severity = Column(String(32), nullable=False, index=True)
    detector_source = Column(String(32), nullable=False, default="RULE")
    override_locked = Column(Boolean, nullable=False, default=False)
    confidence = Column(Float, nullable=False, default=1.0)
    matched_text = Column(Text, nullable=True)
    explanation = Column(Text, nullable=False)
    status = Column(String(32), nullable=False, default="OPEN", index=True)
    created_at = Column(DateTime(timezone=True), default=_utcnow, nullable=False)

    evaluation = relationship("Evaluation", back_populates="violations")
    conversation = relationship("Conversation", back_populates="violations")
    policy = relationship("Policy", back_populates="violations")
    policy_version = relationship("PolicyVersion")


class InvariantResult(Base):
    __tablename__ = "invariant_results"

    id = Column(String(36), primary_key=True, default=_uuid)
    evaluation_id = Column(
        String(36), ForeignKey("evaluations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    conversation_id = Column(
        String(36), ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    invariant_code = Column(String(32), nullable=False, index=True)
    invariant_name = Column(String(128), nullable=False)
    passed = Column(Boolean, nullable=False, index=True)
    details = Column(Text, nullable=False)
    checked_at = Column(DateTime(timezone=True), default=_utcnow, nullable=False)

    evaluation = relationship("Evaluation", back_populates="invariant_results")
    conversation = relationship("Conversation", back_populates="invariant_results")


class ReviewRecord(Base):
    __tablename__ = "review_records"

    id = Column(String(36), primary_key=True, default=_uuid)
    conversation_id = Column(
        String(36), ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    evaluation_id = Column(
        String(36), ForeignKey("evaluations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    reviewer_id = Column(String(36), ForeignKey("users.id"), nullable=True)
    reviewer_name = Column(String(128), nullable=False)
    action = Column(String(32), nullable=False)
    previous_decision = Column(String(32), nullable=False)
    new_decision = Column(String(32), nullable=False)
    comments = Column(Text, nullable=False)
    reviewed_at = Column(DateTime(timezone=True), default=_utcnow, nullable=False, index=True)

    conversation = relationship("Conversation", back_populates="reviews")
    evaluation = relationship("Evaluation", back_populates="reviews")
    reviewer = relationship("User", back_populates="reviews")


class AuditLog(Base):
    __tablename__ = "audit_logs"
    __table_args__ = (
        Index("ix_audit_event_time", "event_type", "created_at"),
    )

    id = Column(String(36), primary_key=True, default=_uuid)
    event_type = Column(String(64), nullable=False, index=True)
    conversation_id = Column(String(36), nullable=True, index=True)
    evaluation_id = Column(String(36), nullable=True, index=True)
    actor = Column(String(128), nullable=False, default="system")
    decision = Column(String(32), nullable=True)
    policy_version = Column(String(128), nullable=True)
    model_version = Column(String(64), nullable=True)
    details_json = Column(JSON, nullable=False, default=dict)
    created_at = Column(DateTime(timezone=True), default=_utcnow, nullable=False, index=True)


class ProcessingJob(Base):
    __tablename__ = "processing_jobs"

    id = Column(String(36), primary_key=True, default=_uuid)
    conversation_id = Column(
        String(36), ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    celery_task_id = Column(String(128), nullable=True, index=True)
    idempotency_key = Column(String(128), unique=True, nullable=False, index=True)
    status = Column(String(32), nullable=False, default="QUEUED", index=True)
    attempts = Column(Integer, nullable=False, default=0)
    max_retries = Column(Integer, nullable=False, default=3)
    error_message = Column(Text, nullable=True)
    queued_at = Column(DateTime(timezone=True), default=_utcnow, nullable=False)
    started_at = Column(DateTime(timezone=True), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    duration_ms = Column(Float, nullable=True)

    conversation = relationship("Conversation", back_populates="jobs")
