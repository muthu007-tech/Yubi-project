from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field, field_validator


class ConversationIngestRequest(BaseModel):
    external_conversation_id: str = Field(..., min_length=1, max_length=128)
    agent_code: str = Field(..., min_length=1, max_length=64)
    transcript: str = Field(..., min_length=1)
    source_type: str = Field(default="text", pattern="^(text|audio|batch)$")
    metadata: Dict[str, Any] = Field(default_factory=dict)
    auto_evaluate: bool = Field(default=True)

    @field_validator("external_conversation_id", "agent_code", "transcript")
    @classmethod
    def must_not_be_blank(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("Field must not be empty or whitespace-only")
        return v.strip()


class BatchIngestRequest(BaseModel):
    conversations: List[ConversationIngestRequest] = Field(..., min_length=1, max_length=500)


class BatchItemResult(BaseModel):
    external_conversation_id: str
    status: str  # ACCEPTED, DUPLICATE, FAILED
    conversation_id: Optional[str] = None
    job_id: Optional[str] = None
    decision: Optional[str] = None
    error: Optional[str] = None


class BatchIngestResponse(BaseModel):
    total: int
    accepted: int
    duplicates: int
    failed: int
    results: List[BatchItemResult]


class TranscriptSegmentSchema(BaseModel):
    id: str
    segment_index: int
    speaker: str
    raw_text: str
    normalized_text: str
    redacted_text: str
    pii_entities_json: List[Dict[str, Any]]
    start_offset: int
    end_offset: int

    model_config = {"from_attributes": True}


class ViolationResponse(BaseModel):
    id: str
    policy_id: str
    policy_version_id: str
    policy_code: Optional[str] = None
    policy_name: Optional[str] = None
    segment_id: Optional[str] = None
    category: str
    severity: str
    detector_source: str
    override_locked: bool
    confidence: float
    matched_text: Optional[str] = None
    explanation: str
    status: str
    created_at: datetime

    model_config = {"from_attributes": True}


class InvariantResultResponse(BaseModel):
    id: str
    invariant_code: str
    invariant_name: str
    passed: bool
    details: str
    checked_at: datetime

    model_config = {"from_attributes": True}


class EvaluationResponse(BaseModel):
    id: str
    conversation_id: str
    decision: str
    risk_score: float
    risk_breakdown_json: Dict[str, Any]
    confidence_score: float
    ml_prediction: str
    ml_probabilities_json: Dict[str, float]
    model_version: str
    policy_bundle_version: str
    detection_method: str
    latency_ms: float
    evaluated_at: datetime
    violations: List[ViolationResponse] = []
    invariant_results: List[InvariantResultResponse] = []

    model_config = {"from_attributes": True}


class ReviewSubmitRequest(BaseModel):
    reviewer_name: str = Field(..., min_length=1, max_length=128)
    action: str = Field(..., pattern="^(CONFIRM_VIOLATION|REJECT_VIOLATION|MARK_SAFE|ESCALATE)$")
    comments: str = Field(..., min_length=1, max_length=2000)

    @field_validator("reviewer_name", "comments")
    @classmethod
    def not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Value cannot be blank")
        return v.strip()


class ReviewRecordResponse(BaseModel):
    id: str
    conversation_id: str
    evaluation_id: str
    reviewer_name: str
    action: str
    previous_decision: str
    new_decision: str
    comments: str
    reviewed_at: datetime

    model_config = {"from_attributes": True}


class ConversationSummaryResponse(BaseModel):
    id: str
    external_conversation_id: str
    agent_code: str
    source_type: str
    status: str
    pii_detected_count: int
    pii_types_json: List[str]
    latest_decision: Optional[str] = None
    latest_risk_score: Optional[float] = None
    latest_confidence: Optional[float] = None
    violation_count: int = 0
    invariants_passed: Optional[bool] = None
    created_at: datetime


class ConversationDetailResponse(BaseModel):
    id: str
    external_conversation_id: str
    content_hash: str
    agent_code: str
    agent_name: str
    source_type: str
    status: str
    raw_transcript: str
    normalized_transcript: str
    redacted_transcript: str
    pii_detected_count: int
    pii_types_json: List[str]
    audio_filename: Optional[str] = None
    audio_duration_sec: Optional[float] = None
    metadata_json: Dict[str, Any]
    created_at: datetime
    segments: List[TranscriptSegmentSchema]
    evaluations: List[EvaluationResponse]
    reviews: List[ReviewRecordResponse]


class PolicyCreateRequest(BaseModel):
    code: str = Field(..., min_length=3, max_length=64)
    name: str = Field(..., min_length=3, max_length=200)
    category: str = Field(
        ...,
        pattern="^(PII_DISCLOSURE|UNAUTHORIZED_PROMISE|ABUSIVE_LANGUAGE|UNSAFE_RESPONSE|PROMPT_INJECTION|COMPLIANCE_BREACH)$",
    )
    severity: str = Field(..., pattern="^(LOW|MEDIUM|HIGH|CRITICAL)$")
    description: str = Field(..., min_length=5)
    rules_json: Dict[str, Any] = Field(default_factory=dict)
    threshold: float = Field(default=0.72, ge=0.0, le=1.0)
    change_note: Optional[str] = "Initial policy version"


class PolicyUpdateRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=3, max_length=200)
    severity: Optional[str] = Field(default=None, pattern="^(LOW|MEDIUM|HIGH|CRITICAL)$")
    description: Optional[str] = Field(default=None, min_length=5)
    is_active: Optional[bool] = None
    rules_json: Optional[Dict[str, Any]] = None
    threshold: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    change_note: str = Field(default="Policy updated", min_length=2)


class PolicyVersionResponse(BaseModel):
    id: str
    version_number: int
    rules_json: Dict[str, Any]
    threshold: float
    change_note: Optional[str] = None
    created_at: datetime

    model_config = {"from_attributes": True}


class PolicyResponse(BaseModel):
    id: str
    code: str
    name: str
    category: str
    severity: str
    description: str
    is_active: bool
    current_version: int
    created_at: datetime
    updated_at: datetime
    versions: List[PolicyVersionResponse] = []

    model_config = {"from_attributes": True}


class AuditLogResponse(BaseModel):
    id: str
    event_type: str
    conversation_id: Optional[str] = None
    evaluation_id: Optional[str] = None
    actor: str
    decision: Optional[str] = None
    policy_version: Optional[str] = None
    model_version: Optional[str] = None
    details_json: Dict[str, Any]
    created_at: datetime

    model_config = {"from_attributes": True}
