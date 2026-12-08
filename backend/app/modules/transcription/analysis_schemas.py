"""Pydantic schemas for Phase 6.3 Local Contextual Conversation Analysis & Human Review."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

AnalysisCategory = Literal[
    "UNAUTHORIZED_PERSONAL_PAYMENT",
    "CONCEALMENT",
    "UNOFFICIAL_TRANSACTIONS",
    "POTENTIAL_PRICE_MANIPULATION",
    "UNAUTHORIZED_COMMITMENTS",
]
FindingPriority = Literal["LOW", "MEDIUM", "HIGH"]
OverallPriority = Literal["NONE", "LOW", "MEDIUM", "HIGH"]
AnalysisResultStatus = Literal["COMPLETED", "NEEDS_REVIEW", "INSUFFICIENT_EVIDENCE"]
AnalysisJobState = Literal["NOT_STARTED", "QUEUED", "PROCESSING", "COMPLETED", "FAILED"]
FindingReviewStatus = Literal[
    "PENDING_REVIEW",
    "CONFIRMED_POLICY_CONCERN",
    "FALSE_POSITIVE",
    "INSUFFICIENT_EVIDENCE",
    "RESOLVED",
]


class OllamaHealthResponse(BaseModel):
    ai_analysis_enabled: bool
    reachable: bool
    model_available: bool
    model_name: str
    ollama_version: str | None = None
    model_digest: str | None = None
    parameter_size: str | None = None
    quantization_level: str | None = None
    loaded_in_memory: bool = False
    license_summary: str | None = None
    error: str | None = None


class TranscriptCorrectionCreateRequest(BaseModel):
    segment_index: int = Field(..., ge=0)
    source_transcription_segment_id: uuid.UUID | None = None
    corrected_text: str = Field(..., min_length=1, max_length=4000)
    correction_reason: str | None = Field(default=None, max_length=255)


class TranscriptCorrectionResponse(BaseModel):
    id: uuid.UUID
    audio_recording_id: uuid.UUID
    transcription_result_id: uuid.UUID
    source_transcription_segment_id: uuid.UUID | None = None
    segment_index: int
    original_text_snapshot: str
    corrected_text: str
    correction_reason: str | None = None
    is_active: bool
    corrected_by_user_id: uuid.UUID | None = None
    created_at: datetime


class FindingReviewUpdateRequest(BaseModel):
    review_status: FindingReviewStatus
    admin_review_notes: str | None = Field(default=None, max_length=2000)


class ConversationAnalysisJobResponse(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    audio_recording_id: uuid.UUID
    transcription_result_id: uuid.UUID | None = None
    diarization_result_id: uuid.UUID | None = None
    requested_by_user_id: uuid.UUID | None = None
    status: str
    attempt_number: int
    max_attempts: int
    worker_id: str | None = None
    model_name: str
    rule_version: str
    prompt_version: str
    error_message: str | None = None
    queued_at: datetime
    started_at: datetime | None = None
    heartbeat_at: datetime | None = None
    completed_at: datetime | None = None
    processing_duration_seconds: float | None = None
    created_at: datetime
    updated_at: datetime


class ConversationAnalysisFindingResponse(BaseModel):
    id: uuid.UUID
    analysis_result_id: uuid.UUID
    audio_recording_id: uuid.UUID
    category: AnalysisCategory
    review_priority: FindingPriority
    detection_source: Literal["HYBRID", "AI_CONTEXTUAL", "RULE_VERIFIED"]
    evidence_segment_ids: list[str] = Field(default_factory=list)
    evidence_segment_indices: list[int] = Field(default_factory=list)
    exact_quote: str
    highlighted_phrase: str | None = None
    start_seconds: float
    end_seconds: float
    speaker_label: str
    verified_speaker_role: str | None = None
    reason: str
    surrounding_context: str
    alternative_interpretation: str
    recommended_action: str
    review_status: FindingReviewStatus
    reviewed_by_user_id: uuid.UUID | None = None
    reviewed_at: datetime | None = None
    admin_review_notes: str | None = None
    created_at: datetime
    updated_at: datetime


class ConversationAnalysisResultResponse(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    audio_recording_id: uuid.UUID
    analysis_job_id: uuid.UUID
    transcription_result_id: uuid.UUID | None = None
    diarization_result_id: uuid.UUID | None = None
    customer_id: uuid.UUID | None = None
    employee_id: uuid.UUID | None = None
    model_name: str
    model_version: str | None = None
    rule_version: str
    prompt_version: str
    processing_duration_seconds: float
    analysis_status: AnalysisResultStatus
    overall_priority: OverallPriority
    analyzed_segment_count: int
    total_segment_count: int
    coverage_ratio: float
    chunk_count: int
    rejected_ungrounded_count: int
    conversation_overview: str
    discussed_requirements: list[str] = Field(default_factory=list)
    mentioned_amounts: list[dict[str, Any]] = Field(default_factory=list)
    discussed_properties: list[dict[str, Any]] = Field(default_factory=list)
    commitments: list[str] = Field(default_factory=list)
    quality_warnings: list[dict[str, Any]] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    additional_speaker_notice: bool
    prompt_injection_detected: bool
    is_stale: bool
    stale_reason: str | None = None
    human_verification_notice: str = (
        "AI findings highlight potential compliance questions grounded in transcript text only. "
        "Review cited timestamps against original audio before any business decision. "
        "Automated findings never verify official DB prices (Phase 6.4) or confirm fraud."
    )
    created_at: datetime
    updated_at: datetime
    findings: list[ConversationAnalysisFindingResponse] = Field(default_factory=list)


class RecordingAnalysisWorkspaceResponse(BaseModel):
    audio_recording_id: uuid.UUID
    ai_analysis_enabled: bool
    ollama_status: OllamaHealthResponse
    status: AnalysisJobState
    is_stale: bool = False
    stale_reason: str | None = None
    latest_job: ConversationAnalysisJobResponse | None = None
    latest_result: ConversationAnalysisResultResponse | None = None
    corrections: list[TranscriptCorrectionResponse] = Field(default_factory=list)
