"""Pydantic response & request contracts for Phase 6.1 AI Audio Transcription."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.modules.transcription.analysis_schemas import (
    ConversationAnalysisJobResponse,
    ConversationAnalysisResultResponse,
)
from app.modules.transcription.diarization_schemas import (
    SpeakerDiarizationJobResponse,
    SpeakerDiarizationResultResponse,
)
from app.modules.transcription.intelligence_schemas import (
    AiPipelineRunResponse,
    UnifiedAiReportResponse,
)


class TranscriptionSegmentResponse(BaseModel):
    id: uuid.UUID
    sequence_index: int
    start_seconds: float
    end_seconds: float
    text: str
    avg_logprob: float | None = None
    no_speech_prob: float | None = None
    compression_ratio: float | None = None
    words_json: list[dict[str, Any]] | None = None


class TranscriptionResultResponse(BaseModel):
    id: uuid.UUID
    audio_recording_id: uuid.UUID
    transcription_job_id: uuid.UUID
    full_text: str
    detected_language: str | None = None
    language_probability: float | None = None
    audio_duration_seconds: float
    model_name: str
    compute_type: str
    processing_duration_seconds: float
    vad_filter_used: bool
    segment_count: int
    created_at: datetime
    segments: list[TranscriptionSegmentResponse] = Field(default_factory=list)


class TranscriptionJobResponse(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    audio_recording_id: uuid.UUID
    requested_by_user_id: uuid.UUID | None = None
    status: str
    attempt_number: int
    max_attempts: int
    worker_id: str | None = None
    model_name: str
    device: str
    compute_type: str
    requested_language: str
    error_message: str | None = None
    queued_at: datetime
    started_at: datetime | None = None
    heartbeat_at: datetime | None = None
    completed_at: datetime | None = None
    processing_duration_seconds: float | None = None
    created_at: datetime
    updated_at: datetime


class AudioRecordingResponse(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    uploaded_by_user_id: uuid.UUID | None = None
    uploaded_by_name: str | None = None
    customer_id: uuid.UUID | None = None
    customer_name: str | None = None
    employee_id: uuid.UUID | None = None
    employee_name: str | None = None
    business_call_id: uuid.UUID | None = None
    call_recording_id: uuid.UUID | None = None

    title: str
    source_type: str
    notes: str | None = None
    recorded_at: datetime | None = None
    consent_confirmed: bool
    consent_confirmed_at: datetime | None = None

    original_filename: str
    mime_type: str
    size_bytes: int
    sha256_checksum: str
    duration_seconds: float
    sample_rate: int | None = None
    channels: int | None = None
    status: str
    retention_expires_at: datetime | None = None
    deleted_at: datetime | None = None
    deletion_reason: str | None = None
    created_at: datetime
    updated_at: datetime

    latest_job: TranscriptionJobResponse | None = None
    detected_language: str | None = None
    language_probability: float | None = None
    processing_duration_seconds: float | None = None
    segment_count: int | None = None

    diarization_status: str = "NOT_STARTED"
    detected_speaker_count: int | None = None
    possible_additional_speaker: bool = False
    latest_diarization_job: SpeakerDiarizationJobResponse | None = None

    analysis_status: str = "NOT_STARTED"
    analysis_priority: str | None = None
    analysis_findings_count: int | None = None
    analysis_is_stale: bool = False
    latest_analysis_job: ConversationAnalysisJobResponse | None = None

    price_verification_status: str = "NOT_STARTED"
    price_verification_outcome: str | None = None
    price_verification_priority: str | None = None
    price_verification_is_stale: bool = False
    price_discrepancy_count: int | None = None

    pipeline_status: str = "NOT_STARTED"
    pipeline_completed_stages: int = 0
    pipeline_total_stages: int = 8
    latest_report_version: int | None = None
    ingestion_provider: str | None = None


class AudioRecordingDetailResponse(AudioRecordingResponse):
    jobs: list[TranscriptionJobResponse] = Field(default_factory=list)
    latest_result: TranscriptionResultResponse | None = None
    diarization_jobs: list[SpeakerDiarizationJobResponse] = Field(default_factory=list)
    latest_diarization_result: SpeakerDiarizationResultResponse | None = None
    analysis_jobs: list[ConversationAnalysisJobResponse] = Field(default_factory=list)
    latest_analysis_result: ConversationAnalysisResultResponse | None = None
    latest_pipeline_run: AiPipelineRunResponse | None = None
    latest_report: UnifiedAiReportResponse | None = None


class PaginatedAudioRecordingsResponse(BaseModel):
    items: list[AudioRecordingResponse]
    total: int
    page: int
    page_size: int


class TranscriptionOverviewResponse(BaseModel):
    ai_transcription_enabled: bool
    whisper_model: str
    whisper_device: str
    whisper_compute_type: str
    total_recordings: int
    available_recordings: int
    queued_jobs: int
    processing_jobs: int
    completed_transcriptions: int
    failed_jobs: int
    total_processed_audio_seconds: float
    languages_detected: list[str] = Field(default_factory=list)
    diarization_enabled: bool = True
    diarization_model: str = "pyannote/speaker-diarization-community-1"
    diarization_completed_count: int = 0
    diarization_active_jobs: int = 0
    ai_analysis_enabled: bool = True
    analysis_model: str = "qwen3:4b"
    analysis_completed_count: int = 0
    analysis_high_priority_count: int = 0
    analysis_active_jobs: int = 0
    price_verification_enabled: bool = True
    price_verification_completed_count: int = 0
    price_discrepancy_high_count: int = 0
    price_verification_active_jobs: int = 0


class TranscriptionStartRequest(BaseModel):
    requested_language: str = Field(default="auto", max_length=16)


class AudioRecordingDeleteRequest(BaseModel):
    reason: str = Field(
        default="Administrator manual deletion",
        min_length=3,
        max_length=255,
    )
