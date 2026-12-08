"""Pydantic request & response contracts for Phase 6.2 Speaker Diarization."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

SpeakerRole = Literal[
    "SALESPERSON",
    "CUSTOMER",
    "ADDITIONAL_PARTICIPANT",
    "UNKNOWN",
]


class DiarizationStartRequest(BaseModel):
    auto_speaker_count: bool = True
    expected_speakers: int | None = Field(default=None, ge=1, le=20)
    min_speakers: int | None = Field(default=None, ge=1, le=20)
    max_speakers: int | None = Field(default=None, ge=1, le=20)

    @model_validator(mode="after")
    def validate_bounds(self) -> DiarizationStartRequest:
        if (
            self.min_speakers is not None
            and self.max_speakers is not None
            and self.min_speakers > self.max_speakers
        ):
            raise ValueError("min_speakers cannot exceed max_speakers.")
        if not self.auto_speaker_count and self.expected_speakers is None:
            raise ValueError(
                "expected_speakers is required when auto_speaker_count is disabled."
            )
        return self


class SpeakerAttributionUpdateRequest(BaseModel):
    assigned_role: SpeakerRole
    display_name: str | None = Field(default=None, max_length=120)
    attribution_note: str | None = Field(default=None, max_length=255)


class SpeakerDiarizationJobResponse(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    audio_recording_id: uuid.UUID
    transcription_result_id: uuid.UUID | None = None
    requested_by_user_id: uuid.UUID | None = None
    status: str
    attempt_number: int
    max_attempts: int
    worker_id: str | None = None
    model_name: str
    device: str
    auto_speaker_count: bool
    expected_speakers: int | None = None
    min_speakers: int | None = None
    max_speakers: int | None = None
    error_message: str | None = None
    queued_at: datetime
    started_at: datetime | None = None
    heartbeat_at: datetime | None = None
    completed_at: datetime | None = None
    processing_duration_seconds: float | None = None
    created_at: datetime
    updated_at: datetime


class DetectedSpeakerResponse(BaseModel):
    id: uuid.UUID
    diarization_result_id: uuid.UUID
    audio_recording_id: uuid.UUID
    speaker_label: str
    display_name: str | None = None
    assigned_role: SpeakerRole
    role_confirmed_by_user_id: uuid.UUID | None = None
    role_confirmed_at: datetime | None = None
    attribution_note: str | None = None
    total_speaking_seconds: float
    exclusive_speaking_seconds: float
    turn_count: int
    speaking_percentage: float
    is_additional_speaker: bool
    created_at: datetime
    updated_at: datetime


class SpeakerIntervalResponse(BaseModel):
    id: uuid.UUID
    diarization_result_id: uuid.UUID
    detected_speaker_id: uuid.UUID | None = None
    speaker_label: str
    timeline_kind: Literal["REGULAR", "EXCLUSIVE"]
    sequence_index: int
    start_seconds: float
    end_seconds: float
    duration_seconds: float
    is_overlapping: bool
    overlapping_speakers: list[str] = Field(default_factory=list)


class SpeakerAttributedSegmentResponse(BaseModel):
    id: uuid.UUID
    diarization_result_id: uuid.UUID
    transcription_result_id: uuid.UUID | None = None
    source_transcription_segment_id: uuid.UUID | None = None
    detected_speaker_id: uuid.UUID | None = None
    sequence_index: int
    speaker_label: str
    display_name: str | None = None
    assigned_role: SpeakerRole | None = None
    attribution_status: Literal["ASSIGNED", "UNCERTAIN"]
    attribution_confidence: float | None = None
    overlap_detected: bool
    split_from_word_timestamps: bool
    start_seconds: float
    end_seconds: float
    text: str


class SpeakerDiarizationResultResponse(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    audio_recording_id: uuid.UUID
    diarization_job_id: uuid.UUID
    transcription_result_id: uuid.UUID | None = None
    is_stale_against_transcript: bool = False
    model_name: str
    model_attribution: str
    processing_duration_seconds: float
    audio_duration_seconds: float
    detected_speaker_count: int
    expected_speaker_count: int | None = None
    possible_additional_speaker: bool
    overlap_segment_count: int
    total_overlap_seconds: float
    total_speech_seconds: float
    overlap_counting_note: str = (
        "Individual speaking durations come from overlap-aware diarization intervals; "
        "overlapping speech counts toward each active participant, so speaking share reflects fraction of total active speaker time."
    )
    summary_metadata_json: dict[str, Any] | None = None
    created_at: datetime
    updated_at: datetime
    speakers: list[DetectedSpeakerResponse] = Field(default_factory=list)
    intervals: list[SpeakerIntervalResponse] = Field(default_factory=list)
    attributed_segments: list[SpeakerAttributedSegmentResponse] = Field(
        default_factory=list
    )


class RecordingDiarizationWorkspaceResponse(BaseModel):
    audio_recording_id: uuid.UUID
    diarization_enabled: bool
    status: Literal["NOT_STARTED", "QUEUED", "PROCESSING", "COMPLETED", "FAILED"]
    latest_job: SpeakerDiarizationJobResponse | None = None
    latest_result: SpeakerDiarizationResultResponse | None = None
