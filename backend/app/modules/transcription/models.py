"""PostgreSQL models for private audio ingestion, durable transcription jobs, results, and segments."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class AudioRecording(Base):
    """Reusable consented audio recording metadata & private storage reference."""

    __tablename__ = "audio_recordings"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("companies.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    uploaded_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    customer_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("customers.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    employee_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    business_call_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("business_calls.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    call_recording_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("call_recordings.id", ondelete="SET NULL"),
        nullable=True,
        unique=True,
    )

    title: Mapped[str] = mapped_column(String(200), nullable=False)
    source_type: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="MANUAL_UPLOAD",
        server_default="MANUAL_UPLOAD",
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    recorded_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    consent_confirmed: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    consent_confirmed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    consent_confirmed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    storage_backend: Mapped[str] = mapped_column(
        String(32), nullable=False, default="local", server_default="local"
    )
    object_key: Mapped[str | None] = mapped_column(String(500), nullable=True)
    mime_type: Mapped[str] = mapped_column(String(64), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256_checksum: Mapped[str] = mapped_column(String(64), nullable=False)
    duration_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    sample_rate: Mapped[int | None] = mapped_column(Integer, nullable=True)
    channels: Mapped[int | None] = mapped_column(Integer, nullable=True)

    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="AVAILABLE", server_default="AVAILABLE"
    )
    retention_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    deleted_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    deletion_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=text("now()")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        onupdate=utc_now,
        server_default=text("now()"),
    )

    jobs: Mapped[list[TranscriptionJob]] = relationship(
        back_populates="audio_recording",
        cascade="all, delete-orphan",
        order_by="desc(TranscriptionJob.created_at)",
    )
    results: Mapped[list[TranscriptionResult]] = relationship(
        back_populates="audio_recording",
        cascade="all, delete-orphan",
        order_by="desc(TranscriptionResult.created_at)",
    )
    diarization_jobs: Mapped[list[SpeakerDiarizationJob]] = relationship(
        back_populates="audio_recording",
        cascade="all, delete-orphan",
        order_by="desc(SpeakerDiarizationJob.created_at)",
    )
    diarization_results: Mapped[list[SpeakerDiarizationResult]] = relationship(
        back_populates="audio_recording",
        cascade="all, delete-orphan",
        order_by="desc(SpeakerDiarizationResult.created_at)",
    )

    __table_args__ = (
        CheckConstraint(
            "source_type IN ('MANUAL_UPLOAD', 'EXOTEL_RECORDING')",
            name="audio_recordings_source_type_valid",
        ),
        CheckConstraint(
            "status IN ('AVAILABLE', 'DELETED')",
            name="audio_recordings_status_valid",
        ),
        CheckConstraint(
            "duration_seconds >= 0 AND size_bytes >= 0",
            name="audio_recordings_measurements_non_negative",
        ),
        Index(
            "ix_audio_recordings_company_created",
            "company_id",
            "created_at",
        ),
        Index(
            "ix_audio_recordings_company_status",
            "company_id",
            "status",
        ),
    )


class TranscriptionJob(Base):
    """Durable PostgreSQL-backed transcription job queue and execution history."""

    __tablename__ = "transcription_jobs"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("companies.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    audio_recording_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("audio_recordings.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    requested_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="QUEUED", server_default="QUEUED"
    )
    attempt_number: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, server_default="1"
    )
    max_attempts: Mapped[int] = mapped_column(
        Integer, nullable=False, default=3, server_default="3"
    )
    worker_id: Mapped[str | None] = mapped_column(String(120), nullable=True)

    model_name: Mapped[str] = mapped_column(String(64), nullable=False)
    device: Mapped[str] = mapped_column(String(32), nullable=False)
    compute_type: Mapped[str] = mapped_column(String(32), nullable=False)
    requested_language: Mapped[str] = mapped_column(
        String(16), nullable=False, default="auto", server_default="auto"
    )

    error_message: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    queued_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=text("now()")
    )
    started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    heartbeat_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    processing_duration_seconds: Mapped[float | None] = mapped_column(
        Float, nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=text("now()")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        onupdate=utc_now,
        server_default=text("now()"),
    )

    audio_recording: Mapped[AudioRecording] = relationship(back_populates="jobs")
    result: Mapped[TranscriptionResult | None] = relationship(
        back_populates="job", uselist=False, cascade="all, delete-orphan"
    )

    __table_args__ = (
        CheckConstraint(
            "status IN ('QUEUED', 'PROCESSING', 'COMPLETED', 'FAILED')",
            name="transcription_jobs_status_valid",
        ),
        CheckConstraint(
            "attempt_number >= 1 AND max_attempts >= 1",
            name="transcription_jobs_attempts_valid",
        ),
        Index(
            "ix_transcription_jobs_status_queued",
            "status",
            "queued_at",
        ),
        Index(
            "ix_transcription_jobs_company_status",
            "company_id",
            "status",
        ),
        Index(
            "uq_transcription_jobs_one_active_per_recording",
            "audio_recording_id",
            unique=True,
            postgresql_where=text("status IN ('QUEUED', 'PROCESSING')"),
        ),
    )


class TranscriptionResult(Base):
    """Persisted Faster-Whisper transcript output and language detection metadata."""

    __tablename__ = "transcription_results"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("companies.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    audio_recording_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("audio_recordings.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    transcription_job_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("transcription_jobs.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )

    full_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    detected_language: Mapped[str | None] = mapped_column(String(16), nullable=True)
    language_probability: Mapped[float | None] = mapped_column(Float, nullable=True)
    audio_duration_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    model_name: Mapped[str] = mapped_column(String(64), nullable=False)
    compute_type: Mapped[str] = mapped_column(String(32), nullable=False)
    processing_duration_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    vad_filter_used: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    segment_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=text("now()")
    )

    audio_recording: Mapped[AudioRecording] = relationship(back_populates="results")
    job: Mapped[TranscriptionJob] = relationship(back_populates="result")
    segments: Mapped[list[TranscriptionSegment]] = relationship(
        back_populates="result",
        cascade="all, delete-orphan",
        order_by="TranscriptionSegment.sequence_index",
    )


class TranscriptionSegment(Base):
    """Timestamped segment row belonging to a transcription result."""

    __tablename__ = "transcription_segments"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("companies.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    transcription_result_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("transcription_results.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    sequence_index: Mapped[int] = mapped_column(Integer, nullable=False)
    start_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    end_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    avg_logprob: Mapped[float | None] = mapped_column(Float, nullable=True)
    no_speech_prob: Mapped[float | None] = mapped_column(Float, nullable=True)
    compression_ratio: Mapped[float | None] = mapped_column(Float, nullable=True)
    words_json: Mapped[list[dict[str, Any]] | None] = mapped_column(
        JSONB, nullable=True
    )

    result: Mapped[TranscriptionResult] = relationship(back_populates="segments")

    __table_args__ = (
        UniqueConstraint(
            "transcription_result_id",
            "sequence_index",
            name="uq_transcription_segments_result_seq",
        ),
        CheckConstraint(
            "start_seconds >= 0 AND end_seconds >= start_seconds",
            name="transcription_segments_time_bounds_valid",
        ),
    )


class SpeakerDiarizationJob(Base):
    """Durable PostgreSQL-backed speaker diarization queue and execution history."""

    __tablename__ = "speaker_diarization_jobs"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("companies.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    audio_recording_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("audio_recordings.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    transcription_result_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("transcription_results.id", ondelete="SET NULL"),
        nullable=True,
    )
    requested_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="QUEUED", server_default="QUEUED"
    )
    attempt_number: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, server_default="1"
    )
    max_attempts: Mapped[int] = mapped_column(
        Integer, nullable=False, default=3, server_default="3"
    )
    worker_id: Mapped[str | None] = mapped_column(String(120), nullable=True)

    model_name: Mapped[str] = mapped_column(String(128), nullable=False)
    device: Mapped[str] = mapped_column(String(32), nullable=False)
    auto_speaker_count: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    expected_speakers: Mapped[int | None] = mapped_column(Integer, nullable=True)
    min_speakers: Mapped[int | None] = mapped_column(Integer, nullable=True)
    max_speakers: Mapped[int | None] = mapped_column(Integer, nullable=True)

    error_message: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    queued_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=text("now()")
    )
    started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    heartbeat_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    processing_duration_seconds: Mapped[float | None] = mapped_column(
        Float, nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=text("now()")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        onupdate=utc_now,
        server_default=text("now()"),
    )

    audio_recording: Mapped[AudioRecording] = relationship(
        back_populates="diarization_jobs"
    )
    result: Mapped[SpeakerDiarizationResult | None] = relationship(
        back_populates="job", uselist=False, cascade="all, delete-orphan"
    )

    __table_args__ = (
        CheckConstraint(
            "status IN ('QUEUED', 'PROCESSING', 'COMPLETED', 'FAILED')",
            name="diarization_jobs_status_valid",
        ),
        CheckConstraint(
            "attempt_number >= 1 AND max_attempts >= 1",
            name="diarization_jobs_attempts_valid",
        ),
        Index(
            "ix_diarization_jobs_status_queued",
            "status",
            "queued_at",
        ),
        Index(
            "ix_diarization_jobs_company_status",
            "company_id",
            "status",
        ),
        Index(
            "uq_diarization_jobs_one_active_per_recording",
            "audio_recording_id",
            unique=True,
            postgresql_where=text("status IN ('QUEUED', 'PROCESSING')"),
        ),
    )


class SpeakerDiarizationResult(Base):
    """Persisted speaker diarization summary, overlap stats & model attribution."""

    __tablename__ = "speaker_diarization_results"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("companies.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    audio_recording_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("audio_recordings.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    diarization_job_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("speaker_diarization_jobs.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    transcription_result_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("transcription_results.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    model_name: Mapped[str] = mapped_column(String(128), nullable=False)
    model_attribution: Mapped[str] = mapped_column(String(255), nullable=False)
    processing_duration_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    audio_duration_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    detected_speaker_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    expected_speaker_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    possible_additional_speaker: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    overlap_segment_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    total_overlap_seconds: Mapped[float] = mapped_column(
        Float, nullable=False, default=0.0, server_default="0"
    )
    total_speech_seconds: Mapped[float] = mapped_column(
        Float, nullable=False, default=0.0, server_default="0"
    )
    summary_metadata_json: Mapped[dict[str, Any] | None] = mapped_column(
        JSONB, nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=text("now()")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        onupdate=utc_now,
        server_default=text("now()"),
    )

    audio_recording: Mapped[AudioRecording] = relationship(
        back_populates="diarization_results"
    )
    job: Mapped[SpeakerDiarizationJob] = relationship(back_populates="result")
    speakers: Mapped[list[DetectedSpeaker]] = relationship(
        back_populates="diarization_result",
        cascade="all, delete-orphan",
        order_by="DetectedSpeaker.speaker_label",
    )
    intervals: Mapped[list[SpeakerInterval]] = relationship(
        back_populates="diarization_result",
        cascade="all, delete-orphan",
        order_by="SpeakerInterval.start_seconds",
    )
    attributed_segments: Mapped[list[SpeakerAttributedSegment]] = relationship(
        back_populates="diarization_result",
        cascade="all, delete-orphan",
        order_by="SpeakerAttributedSegment.sequence_index",
    )


class DetectedSpeaker(Base):
    """Detected speaker label within a single recording & optional Admin-confirmed role."""

    __tablename__ = "detected_speakers"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("companies.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    diarization_result_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("speaker_diarization_results.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    audio_recording_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("audio_recordings.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    speaker_label: Mapped[str] = mapped_column(String(64), nullable=False)
    display_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    assigned_role: Mapped[str] = mapped_column(
        String(32), nullable=False, default="UNKNOWN", server_default="UNKNOWN"
    )
    role_confirmed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    role_confirmed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    attribution_note: Mapped[str | None] = mapped_column(String(255), nullable=True)

    total_speaking_seconds: Mapped[float] = mapped_column(
        Float, nullable=False, default=0.0, server_default="0"
    )
    exclusive_speaking_seconds: Mapped[float] = mapped_column(
        Float, nullable=False, default=0.0, server_default="0"
    )
    turn_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    speaking_percentage: Mapped[float] = mapped_column(
        Float, nullable=False, default=0.0, server_default="0"
    )
    is_additional_speaker: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=text("now()")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        onupdate=utc_now,
        server_default=text("now()"),
    )

    diarization_result: Mapped[SpeakerDiarizationResult] = relationship(
        back_populates="speakers"
    )

    __table_args__ = (
        UniqueConstraint(
            "diarization_result_id",
            "speaker_label",
            name="uq_detected_speakers_result_label",
        ),
        CheckConstraint(
            "assigned_role IN ('SALESPERSON', 'CUSTOMER', 'ADDITIONAL_PARTICIPANT', 'UNKNOWN')",
            name="detected_speakers_role_valid",
        ),
    )


class SpeakerInterval(Base):
    """Regular (overlap-aware) and Exclusive (turn-aligned) diarization intervals."""

    __tablename__ = "speaker_intervals"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("companies.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    diarization_result_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("speaker_diarization_results.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    detected_speaker_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("detected_speakers.id", ondelete="SET NULL"),
        nullable=True,
    )
    speaker_label: Mapped[str] = mapped_column(String(64), nullable=False)
    timeline_kind: Mapped[str] = mapped_column(String(16), nullable=False)
    sequence_index: Mapped[int] = mapped_column(Integer, nullable=False)
    start_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    end_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    duration_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    is_overlapping: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    overlapping_speakers_json: Mapped[list[str] | None] = mapped_column(
        JSONB, nullable=True
    )

    diarization_result: Mapped[SpeakerDiarizationResult] = relationship(
        back_populates="intervals"
    )

    __table_args__ = (
        UniqueConstraint(
            "diarization_result_id",
            "timeline_kind",
            "sequence_index",
            name="uq_speaker_intervals_result_kind_seq",
        ),
        CheckConstraint(
            "timeline_kind IN ('REGULAR', 'EXCLUSIVE')",
            name="speaker_intervals_kind_valid",
        ),
        CheckConstraint(
            "start_seconds >= 0 AND end_seconds >= start_seconds",
            name="speaker_intervals_time_bounds_valid",
        ),
    )


class SpeakerAttributedSegment(Base):
    """Derived speaker-attributed transcript blocks preserving original Whisper segments intact."""

    __tablename__ = "speaker_attributed_segments"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("companies.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    diarization_result_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("speaker_diarization_results.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    transcription_result_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("transcription_results.id", ondelete="SET NULL"),
        nullable=True,
    )
    source_transcription_segment_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("transcription_segments.id", ondelete="SET NULL"),
        nullable=True,
    )
    detected_speaker_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("detected_speakers.id", ondelete="SET NULL"),
        nullable=True,
    )

    sequence_index: Mapped[int] = mapped_column(Integer, nullable=False)
    speaker_label: Mapped[str] = mapped_column(String(64), nullable=False)
    attribution_status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="ASSIGNED", server_default="ASSIGNED"
    )
    attribution_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    overlap_detected: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    split_from_word_timestamps: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    start_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    end_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)

    diarization_result: Mapped[SpeakerDiarizationResult] = relationship(
        back_populates="attributed_segments"
    )

    __table_args__ = (
        UniqueConstraint(
            "diarization_result_id",
            "sequence_index",
            name="uq_speaker_attributed_segments_result_seq",
        ),
        CheckConstraint(
            "attribution_status IN ('ASSIGNED', 'UNCERTAIN')",
            name="speaker_attributed_segments_status_valid",
        ),
        CheckConstraint(
            "start_seconds >= 0 AND end_seconds >= start_seconds",
            name="speaker_attributed_segments_time_bounds_valid",
        ),
    )
