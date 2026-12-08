"""PostgreSQL models for private audio ingestion, durable transcription jobs, results, and segments."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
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
    ingestion_provider: Mapped[str | None] = mapped_column(String(64), nullable=True)
    external_recording_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    consent_reference: Mapped[str | None] = mapped_column(String(255), nullable=True)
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
    transcript_corrections: Mapped[list[TranscriptCorrection]] = relationship(
        back_populates="audio_recording",
        cascade="all, delete-orphan",
        order_by="desc(TranscriptCorrection.created_at)",
    )
    analysis_jobs: Mapped[list[ConversationAnalysisJob]] = relationship(
        back_populates="audio_recording",
        cascade="all, delete-orphan",
        order_by="desc(ConversationAnalysisJob.created_at)",
    )
    analysis_results: Mapped[list[ConversationAnalysisResult]] = relationship(
        back_populates="audio_recording",
        cascade="all, delete-orphan",
        order_by="desc(ConversationAnalysisResult.created_at)",
    )
    price_verification_jobs: Mapped[list[PropertyPriceVerificationJob]] = relationship(
        back_populates="audio_recording",
        cascade="all, delete-orphan",
        order_by="desc(PropertyPriceVerificationJob.created_at)",
    )
    price_verification_results: Mapped[list[PriceVerificationResult]] = relationship(
        back_populates="audio_recording",
        cascade="all, delete-orphan",
        order_by="desc(PriceVerificationResult.created_at)",
    )
    pipeline_runs: Mapped[list[AiPipelineRun]] = relationship(
        back_populates="audio_recording",
        cascade="all, delete-orphan",
        order_by="desc(AiPipelineRun.created_at)",
    )
    unified_reports: Mapped[list[UnifiedAiReport]] = relationship(
        back_populates="audio_recording",
        cascade="all, delete-orphan",
        order_by="desc(UnifiedAiReport.created_at)",
    )
    notifications: Mapped[list[AdminNotification]] = relationship(
        back_populates="audio_recording",
        cascade="all, delete-orphan",
        order_by="desc(AdminNotification.created_at)",
    )

    __table_args__ = (
        CheckConstraint(
            "source_type IN ('MANUAL_UPLOAD', 'EXOTEL_RECORDING', 'AUTHORIZED_DEVICE_RECORDING')",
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
        Index(
            "uq_audio_recordings_provider_ext",
            "company_id",
            "ingestion_provider",
            "external_recording_id",
            unique=True,
            postgresql_where=text(
                "ingestion_provider IS NOT NULL AND external_recording_id IS NOT NULL"
            ),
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


class TranscriptCorrection(Base):
    """Administrator-verified versioned corrections preserving original Whisper text intact."""

    __tablename__ = "transcript_corrections"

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
    transcription_result_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("transcription_results.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    source_transcription_segment_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("transcription_segments.id", ondelete="SET NULL"),
        nullable=True,
    )
    segment_index: Mapped[int] = mapped_column(Integer, nullable=False)
    original_text_snapshot: Mapped[str] = mapped_column(Text, nullable=False)
    corrected_text: Mapped[str] = mapped_column(Text, nullable=False)
    correction_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    corrected_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=text("now()")
    )

    audio_recording: Mapped[AudioRecording] = relationship(
        back_populates="transcript_corrections"
    )

    __table_args__ = (
        CheckConstraint("segment_index >= 0", name="transcript_corrections_seg_non_neg"),
        Index(
            "ix_transcript_corrections_rec_tx",
            "audio_recording_id",
            "transcription_result_id",
        ),
    )


class ConversationAnalysisJob(Base):
    """Durable PostgreSQL-backed conversation analysis queue for Qwen3 + hybrid rules."""

    __tablename__ = "conversation_analysis_jobs"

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
    diarization_result_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("speaker_diarization_results.id", ondelete="SET NULL"),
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

    model_name: Mapped[str] = mapped_column(String(64), nullable=False)
    rule_version: Mapped[str] = mapped_column(String(32), nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(32), nullable=False)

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
        back_populates="analysis_jobs"
    )
    result: Mapped[ConversationAnalysisResult | None] = relationship(
        back_populates="job", uselist=False, cascade="all, delete-orphan"
    )

    __table_args__ = (
        CheckConstraint(
            "status IN ('QUEUED', 'PROCESSING', 'COMPLETED', 'FAILED')",
            name="analysis_jobs_status_valid",
        ),
        CheckConstraint(
            "attempt_number >= 1 AND max_attempts >= 1",
            name="analysis_jobs_attempts_valid",
        ),
        Index(
            "ix_analysis_jobs_status_queued",
            "status",
            "queued_at",
        ),
        Index(
            "ix_analysis_jobs_company_status",
            "company_id",
            "status",
        ),
        Index(
            "uq_analysis_jobs_one_active_per_recording",
            "audio_recording_id",
            unique=True,
            postgresql_where=text("status IN ('QUEUED', 'PROCESSING')"),
        ),
    )


class ConversationAnalysisResult(Base):
    """Persisted versioned contextual analysis summary, quality report & monetary mentions."""

    __tablename__ = "conversation_analysis_results"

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
    analysis_job_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("conversation_analysis_jobs.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    transcription_result_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("transcription_results.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    diarization_result_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("speaker_diarization_results.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    customer_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("customers.id", ondelete="SET NULL"),
        nullable=True,
    )
    employee_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    model_name: Mapped[str] = mapped_column(String(64), nullable=False)
    model_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    rule_version: Mapped[str] = mapped_column(String(32), nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(32), nullable=False)
    processing_duration_seconds: Mapped[float] = mapped_column(Float, nullable=False)

    analysis_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="COMPLETED", server_default="COMPLETED"
    )
    overall_priority: Mapped[str] = mapped_column(
        String(16), nullable=False, default="NONE", server_default="NONE"
    )
    analyzed_segment_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    total_segment_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    coverage_ratio: Mapped[float] = mapped_column(
        Float, nullable=False, default=1.0, server_default="1"
    )
    chunk_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, server_default="1"
    )
    rejected_ungrounded_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )

    conversation_overview: Mapped[str] = mapped_column(Text, nullable=False, default="")
    discussed_requirements_json: Mapped[list[str] | None] = mapped_column(
        JSONB, nullable=True
    )
    mentioned_amounts_json: Mapped[list[dict[str, Any]] | None] = mapped_column(
        JSONB, nullable=True
    )
    discussed_properties_json: Mapped[list[dict[str, Any]] | None] = mapped_column(
        JSONB, nullable=True
    )
    commitments_json: Mapped[list[str] | None] = mapped_column(JSONB, nullable=True)
    quality_warnings_json: Mapped[list[dict[str, Any]] | None] = mapped_column(
        JSONB, nullable=True
    )
    limitations_json: Mapped[list[str] | None] = mapped_column(JSONB, nullable=True)

    additional_speaker_notice: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    prompt_injection_detected: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    is_stale: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    stale_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)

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
        back_populates="analysis_results"
    )
    job: Mapped[ConversationAnalysisJob] = relationship(back_populates="result")
    findings: Mapped[list[ConversationAnalysisFinding]] = relationship(
        back_populates="analysis_result",
        cascade="all, delete-orphan",
        order_by="ConversationAnalysisFinding.start_seconds",
    )

    __table_args__ = (
        CheckConstraint(
            "analysis_status IN ('COMPLETED', 'NEEDS_REVIEW', 'INSUFFICIENT_EVIDENCE')",
            name="analysis_results_status_valid",
        ),
        CheckConstraint(
            "overall_priority IN ('NONE', 'LOW', 'MEDIUM', 'HIGH')",
            name="analysis_results_priority_valid",
        ),
    )


class ConversationAnalysisFinding(Base):
    """Evidence-grounded suspicious statement finding & administrator review state."""

    __tablename__ = "conversation_analysis_findings"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("companies.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    analysis_result_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("conversation_analysis_results.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    audio_recording_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("audio_recordings.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    category: Mapped[str] = mapped_column(String(48), nullable=False)
    review_priority: Mapped[str] = mapped_column(String(16), nullable=False)
    detection_source: Mapped[str] = mapped_column(
        String(24), nullable=False, default="HYBRID", server_default="HYBRID"
    )
    evidence_segment_ids_json: Mapped[list[str]] = mapped_column(JSONB, nullable=False)
    evidence_segment_indices_json: Mapped[list[int]] = mapped_column(
        JSONB, nullable=False
    )
    exact_quote: Mapped[str] = mapped_column(Text, nullable=False)
    highlighted_phrase: Mapped[str | None] = mapped_column(String(300), nullable=True)
    start_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    end_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    speaker_label: Mapped[str] = mapped_column(String(64), nullable=False)
    verified_speaker_role: Mapped[str | None] = mapped_column(String(32), nullable=True)

    reason: Mapped[str] = mapped_column(Text, nullable=False)
    surrounding_context: Mapped[str] = mapped_column(Text, nullable=False)
    alternative_interpretation: Mapped[str] = mapped_column(Text, nullable=False)
    recommended_action: Mapped[str] = mapped_column(Text, nullable=False)

    review_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="PENDING_REVIEW",
        server_default="PENDING_REVIEW",
    )
    reviewed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    admin_review_notes: Mapped[str | None] = mapped_column(Text, nullable=True)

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

    analysis_result: Mapped[ConversationAnalysisResult] = relationship(
        back_populates="findings"
    )

    __table_args__ = (
        CheckConstraint(
            "category IN ('UNAUTHORIZED_PERSONAL_PAYMENT', 'CONCEALMENT', "
            "'UNOFFICIAL_TRANSACTIONS', 'POTENTIAL_PRICE_MANIPULATION', 'UNAUTHORIZED_COMMITMENTS')",
            name="analysis_findings_category_valid",
        ),
        CheckConstraint(
            "review_priority IN ('LOW', 'MEDIUM', 'HIGH')",
            name="analysis_findings_priority_valid",
        ),
        CheckConstraint(
            "detection_source IN ('HYBRID', 'AI_CONTEXTUAL', 'RULE_VERIFIED')",
            name="analysis_findings_source_valid",
        ),
        CheckConstraint(
            "review_status IN ('PENDING_REVIEW', 'CONFIRMED_POLICY_CONCERN', "
            "'FALSE_POSITIVE', 'INSUFFICIENT_EVIDENCE', 'RESOLVED')",
            name="analysis_findings_review_status_valid",
        ),
        CheckConstraint(
            "start_seconds >= 0 AND end_seconds >= start_seconds",
            name="analysis_findings_time_bounds_valid",
        ),
    )


class PropertyPriceVerificationJob(Base):
    """Durable job record for Phase 6.4 property matching & ledger price verification."""

    __tablename__ = "property_price_verification_jobs"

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
    conversation_analysis_result_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("conversation_analysis_results.id", ondelete="SET NULL"),
        nullable=True,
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
    error_message: Mapped[str | None] = mapped_column(String(1000), nullable=True)

    queued_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=text("now()")
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    processing_duration_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)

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
        back_populates="price_verification_jobs"
    )
    result: Mapped["PriceVerificationResult | None"] = relationship(
        back_populates="job", cascade="all, delete-orphan", uselist=False
    )

    __table_args__ = (
        CheckConstraint(
            "status IN ('QUEUED', 'PROCESSING', 'COMPLETED', 'FAILED')",
            name="price_verify_jobs_status_valid",
        ),
        CheckConstraint(
            "attempt_number >= 1 AND max_attempts >= 1",
            name="price_verify_jobs_attempts_valid",
        ),
        Index(
            "uq_price_verify_jobs_one_active_per_recording",
            "audio_recording_id",
            unique=True,
            postgresql_where=text("status IN ('QUEUED', 'PROCESSING')"),
        ),
    )


class PriceVerificationResult(Base):
    """Persisted versioned snapshot of Phase 6.4 property matching & price discrepancy audit."""

    __tablename__ = "price_verification_results"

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
    verification_job_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("property_price_verification_jobs.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    analysis_result_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("conversation_analysis_results.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    transcription_result_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("transcription_results.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    diarization_result_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("speaker_diarization_results.id", ondelete="SET NULL"),
        nullable=True,
    )

    overall_outcome: Mapped[str] = mapped_column(String(40), nullable=False)
    matching_status: Mapped[str] = mapped_column(String(32), nullable=False)
    review_priority: Mapped[str] = mapped_column(
        String(16), nullable=False, default="LOW", server_default="LOW"
    )
    comparison_date_used: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    comparison_date_source: Mapped[str] = mapped_column(
        String(32), nullable=False, default="MISSING", server_default="MISSING"
    )
    property_inventory_count_snapshot: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    limitations_json: Mapped[list[str] | None] = mapped_column(JSONB, nullable=True)
    summary_json: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)

    is_stale: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    stale_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)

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
        back_populates="price_verification_results"
    )
    job: Mapped[PropertyPriceVerificationJob] = relationship(back_populates="result")
    property_matches: Mapped[list["PriceVerificationPropertyMatch"]] = relationship(
        back_populates="verification_result",
        cascade="all, delete-orphan",
        order_by="PriceVerificationPropertyMatch.created_at",
    )
    monetary_statements: Mapped[list["ExtractedMonetaryStatement"]] = relationship(
        back_populates="verification_result",
        cascade="all, delete-orphan",
        order_by="ExtractedMonetaryStatement.start_seconds",
    )
    findings: Mapped[list["PriceVerificationFinding"]] = relationship(
        back_populates="verification_result",
        cascade="all, delete-orphan",
        order_by="PriceVerificationFinding.created_at",
    )

    __table_args__ = (
        CheckConstraint(
            "overall_outcome IN ('PRICE_MATCHED', 'POTENTIAL_OVERQUOTE', "
            "'POTENTIAL_UNAUTHORIZED_DISCOUNT', 'UNVERIFIED_ADDITIONAL_CHARGE', "
            "'AMBIGUOUS_PROPERTY', 'INSUFFICIENT_PRICE_EVIDENCE', "
            "'HISTORICAL_PRICE_UNAVAILABLE', 'NON_COMPARABLE_AMOUNTS', 'NEEDS_ADMIN_VERIFICATION')",
            name="price_verify_results_outcome_valid",
        ),
        CheckConstraint(
            "matching_status IN ('EXACT_MATCH', 'ADMIN_VERIFIED_MATCH', "
            "'MULTIPLE_CANDIDATES', 'NO_MATCH', 'INSUFFICIENT_INFORMATION')",
            name="price_verify_results_match_status_valid",
        ),
        CheckConstraint(
            "review_priority IN ('NONE', 'LOW', 'MEDIUM', 'HIGH')",
            name="price_verify_results_priority_valid",
        ),
    )


class PriceVerificationPropertyMatch(Base):
    """Company-scoped property matching candidate/confirmation record."""

    __tablename__ = "price_verification_property_matches"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("companies.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    verification_result_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("price_verification_results.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    audio_recording_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("audio_recordings.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    project_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="SET NULL"),
        nullable=True,
    )
    property_unit_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("property_units.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    match_status: Mapped[str] = mapped_column(String(32), nullable=False)
    match_method: Mapped[str] = mapped_column(String(64), nullable=False)
    is_admin_confirmed: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    admin_confirmed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    admin_confirmed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    discussed_project_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    discussed_project_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    discussed_wing_or_tower: Mapped[str | None] = mapped_column(String(64), nullable=True)
    discussed_floor_number: Mapped[str | None] = mapped_column(String(32), nullable=True)
    discussed_unit_number: Mapped[str | None] = mapped_column(String(64), nullable=True)
    discussed_configuration: Mapped[str | None] = mapped_column(String(64), nullable=True)
    discussed_carpet_area: Mapped[str | None] = mapped_column(String(64), nullable=True)

    candidate_units_json: Mapped[list[dict[str, Any]] | None] = mapped_column(
        JSONB, nullable=True
    )
    matching_evidence_json: Mapped[list[str] | None] = mapped_column(JSONB, nullable=True)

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

    verification_result: Mapped[PriceVerificationResult] = relationship(
        back_populates="property_matches"
    )


class ExtractedMonetaryStatement(Base):
    """Normalized monetary mention extracted from transcript with admin verification controls."""

    __tablename__ = "extracted_monetary_statements"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("companies.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    verification_result_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("price_verification_results.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    audio_recording_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("audio_recordings.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    property_match_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("price_verification_property_matches.id", ondelete="SET NULL"),
        nullable=True,
    )

    speaker_label: Mapped[str] = mapped_column(String(64), nullable=False)
    verified_speaker_role: Mapped[str | None] = mapped_column(String(32), nullable=True)
    evidence_segment_ids_json: Mapped[list[str]] = mapped_column(JSONB, nullable=False)
    evidence_segment_indices_json: Mapped[list[int]] = mapped_column(JSONB, nullable=False)
    start_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    end_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    exact_quote: Mapped[str] = mapped_column(Text, nullable=False)

    raw_amount_text: Mapped[str] = mapped_column(String(200), nullable=False)
    currency: Mapped[str] = mapped_column(
        String(24), nullable=False, default="INR", server_default="INR"
    )
    normalized_amount_inr: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    range_min_inr: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    range_max_inr: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    parsed_unit_scale: Mapped[str | None] = mapped_column(String(32), nullable=True)
    classification: Mapped[str] = mapped_column(String(48), nullable=False)
    recipient_or_purpose: Mapped[str | None] = mapped_column(String(255), nullable=True)
    context_note: Mapped[str] = mapped_column(Text, nullable=False, default="")

    is_negated_or_hypothetical: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    is_corrupted_or_uncertain: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    uncertainty_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)

    admin_verified_amount_inr: Mapped[Decimal | None] = mapped_column(
        Numeric(14, 2), nullable=True
    )
    admin_verified_classification: Mapped[str | None] = mapped_column(String(48), nullable=True)
    is_excluded_from_comparison: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    corrected_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    corrected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    correction_notes: Mapped[str | None] = mapped_column(Text, nullable=True)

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

    verification_result: Mapped[PriceVerificationResult] = relationship(
        back_populates="monetary_statements"
    )


class PriceVerificationFinding(Base):
    """Deterministic database-grounded price variance finding & administrator decision."""

    __tablename__ = "price_verification_findings"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("companies.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    verification_result_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("price_verification_results.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    audio_recording_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("audio_recordings.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    property_match_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("price_verification_property_matches.id", ondelete="SET NULL"),
        nullable=True,
    )
    monetary_statement_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("extracted_monetary_statements.id", ondelete="SET NULL"),
        nullable=True,
    )
    linked_analysis_finding_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("conversation_analysis_findings.id", ondelete="SET NULL"),
        nullable=True,
    )
    property_unit_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("property_units.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    pricing_history_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("property_price_history.id", ondelete="SET NULL"),
        nullable=True,
    )
    pricing_version_used: Mapped[int | None] = mapped_column(Integer, nullable=True)
    pricing_effective_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    approved_base_price: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    verified_additional_charges: Mapped[Decimal | None] = mapped_column(
        Numeric(14, 2), nullable=True
    )
    verified_applicable_taxes: Mapped[Decimal | None] = mapped_column(
        Numeric(14, 2), nullable=True
    )
    verified_authorized_discount: Mapped[Decimal | None] = mapped_column(
        Numeric(14, 2), nullable=True
    )
    expected_deal_value: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    quoted_amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    unexplained_difference: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    variance_percentage: Mapped[Decimal | None] = mapped_column(Numeric(8, 2), nullable=True)
    currency: Mapped[str] = mapped_column(
        String(16), nullable=False, default="INR", server_default="INR"
    )

    outcome: Mapped[str] = mapped_column(String(40), nullable=False)
    review_priority: Mapped[str] = mapped_column(String(16), nullable=False)

    evidence_segment_ids_json: Mapped[list[str]] = mapped_column(JSONB, nullable=False)
    evidence_segment_indices_json: Mapped[list[int]] = mapped_column(JSONB, nullable=False)
    exact_quote: Mapped[str | None] = mapped_column(Text, nullable=True)
    speaker_label: Mapped[str | None] = mapped_column(String(64), nullable=True)
    verified_speaker_role: Mapped[str | None] = mapped_column(String(32), nullable=True)
    start_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    end_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)

    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    legitimate_interpretations_json: Mapped[list[str] | None] = mapped_column(
        JSONB, nullable=True
    )
    booking_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("bookings.id", ondelete="SET NULL"),
        nullable=True,
    )
    booking_variance_note: Mapped[str | None] = mapped_column(Text, nullable=True)

    review_status: Mapped[str] = mapped_column(
        String(36),
        nullable=False,
        default="PENDING_REVIEW",
        server_default="PENDING_REVIEW",
    )
    reviewed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    admin_review_notes: Mapped[str | None] = mapped_column(Text, nullable=True)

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

    verification_result: Mapped[PriceVerificationResult] = relationship(
        back_populates="findings"
    )

    __table_args__ = (
        CheckConstraint(
            "outcome IN ('PRICE_MATCHED', 'POTENTIAL_OVERQUOTE', "
            "'POTENTIAL_UNAUTHORIZED_DISCOUNT', 'UNVERIFIED_ADDITIONAL_CHARGE', "
            "'AMBIGUOUS_PROPERTY', 'INSUFFICIENT_PRICE_EVIDENCE', "
            "'HISTORICAL_PRICE_UNAVAILABLE', 'NON_COMPARABLE_AMOUNTS', 'NEEDS_ADMIN_VERIFICATION')",
            name="price_verify_findings_outcome_valid",
        ),
        CheckConstraint(
            "review_priority IN ('LOW', 'MEDIUM', 'HIGH')",
            name="price_verify_findings_priority_valid",
        ),
        CheckConstraint(
            "review_status IN ('PENDING_REVIEW', 'CONFIRMED_PRICE_DISCREPANCY', "
            "'AUTHORIZED_DIFFERENCE', 'FALSE_POSITIVE', 'INSUFFICIENT_EVIDENCE', 'RESOLVED')",
            name="price_verify_findings_review_status_valid",
        ),
    )


class AiPipelineRun(Base):
    """Durable multi-stage automated AI processing pipeline tracker (Phase 6.5)."""

    __tablename__ = "ai_pipeline_runs"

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

    overall_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="QUEUED",
        server_default="QUEUED",
        index=True,
    )
    current_stage: Mapped[str] = mapped_column(
        String(40),
        nullable=False,
        default="AUDIO_VALIDATION",
        server_default="AUDIO_VALIDATION",
    )
    completed_stages_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    total_stages_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=8, server_default=text("8")
    )
    trigger_source: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="MANUAL_PIPELINE",
        server_default="MANUAL_PIPELINE",
    )
    requested_language: Mapped[str] = mapped_column(
        String(16), nullable=False, default="auto", server_default="auto"
    )
    force_recompute: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    retry_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )

    is_stale: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    stale_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    error_stage: Mapped[str | None] = mapped_column(String(40), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    transcription_result_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("transcription_results.id", ondelete="SET NULL"),
        nullable=True,
    )
    diarization_result_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("speaker_diarization_results.id", ondelete="SET NULL"),
        nullable=True,
    )
    analysis_result_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("conversation_analysis_results.id", ondelete="SET NULL"),
        nullable=True,
    )
    price_verification_result_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("price_verification_results.id", ondelete="SET NULL"),
        nullable=True,
    )
    unified_report_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True
    )

    queued_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=text("now()")
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    total_duration_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)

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

    audio_recording: Mapped[AudioRecording] = relationship(back_populates="pipeline_runs")
    stages: Mapped[list[AiPipelineStage]] = relationship(
        back_populates="pipeline_run",
        cascade="all, delete-orphan",
        order_by="asc(AiPipelineStage.stage_order)",
    )

    __table_args__ = (
        CheckConstraint(
            "overall_status IN ('NOT_STARTED', 'QUEUED', 'PROCESSING', 'COMPLETED', "
            "'COMPLETED_WITH_WARNINGS', 'NEEDS_ADMIN_INPUT', 'FAILED', 'CANCELLED')",
            name="ai_pipeline_runs_status_valid",
        ),
        CheckConstraint(
            "trigger_source IN ('MANUAL_PIPELINE', 'AUTO_ON_UPLOAD', 'STAGE_RETRY', 'ADMIN_RESUME', 'INGESTION_WEBHOOK')",
            name="ai_pipeline_runs_trigger_valid",
        ),
        Index(
            "ix_ai_pipeline_runs_company_status",
            "company_id",
            "overall_status",
            "created_at",
        ),
    )


class AiPipelineStage(Base):
    """Per-stage dependency, revision, timing and retry tracking row."""

    __tablename__ = "ai_pipeline_stages"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    pipeline_run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("ai_pipeline_runs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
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

    stage_name: Mapped[str] = mapped_column(String(40), nullable=False)
    stage_order: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="PENDING",
        server_default="PENDING",
    )
    depends_on_stages_json: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, default=list
    )

    related_job_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    related_job_type: Mapped[str | None] = mapped_column(String(40), nullable=True)
    input_revision_ref: Mapped[str | None] = mapped_column(String(128), nullable=True)
    output_revision_ref: Mapped[str | None] = mapped_column(String(128), nullable=True)

    reused_from_cache: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    retry_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    warning_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    duration_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)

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

    pipeline_run: Mapped[AiPipelineRun] = relationship(back_populates="stages")

    __table_args__ = (
        CheckConstraint(
            "stage_name IN ('AUDIO_VALIDATION', 'TRANSCRIPTION', 'SPEAKER_DIARIZATION', "
            "'TRANSCRIPT_QUALITY', 'CONVERSATION_ANALYSIS', 'PROPERTY_MATCHING', "
            "'PRICE_VERIFICATION', 'REPORT_GENERATION')",
            name="ai_pipeline_stages_name_valid",
        ),
        CheckConstraint(
            "status IN ('PENDING', 'QUEUED', 'PROCESSING', 'COMPLETED', "
            "'COMPLETED_WITH_WARNINGS', 'NEEDS_ADMIN_INPUT', 'REUSED_CACHED', "
            "'SKIPPED', 'FAILED', 'CANCELLED')",
            name="ai_pipeline_stages_status_valid",
        ),
        UniqueConstraint(
            "pipeline_run_id",
            "stage_name",
            name="uq_ai_pipeline_stage_run_name",
        ),
    )


class UnifiedAiReport(Base):
    """Structured evidence-grounded consolidated AI intelligence report per recording."""

    __tablename__ = "unified_ai_reports"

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
    pipeline_run_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("ai_pipeline_runs.id", ondelete="SET NULL"),
        nullable=True,
    )
    generated_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    report_version: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, server_default=text("1")
    )
    overall_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="COMPLETED",
        server_default="COMPLETED",
    )

    transcription_result_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("transcription_results.id", ondelete="SET NULL"),
        nullable=True,
    )
    diarization_result_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("speaker_diarization_results.id", ondelete="SET NULL"),
        nullable=True,
    )
    analysis_result_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("conversation_analysis_results.id", ondelete="SET NULL"),
        nullable=True,
    )
    price_verification_result_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("price_verification_results.id", ondelete="SET NULL"),
        nullable=True,
    )

    report_payload_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)

    is_stale: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    stale_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)

    generated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=text("now()")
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

    audio_recording: Mapped[AudioRecording] = relationship(back_populates="unified_reports")

    __table_args__ = (
        CheckConstraint(
            "overall_status IN ('COMPLETED', 'COMPLETED_WITH_WARNINGS', 'NEEDS_ADMIN_INPUT', 'PARTIAL')",
            name="unified_ai_reports_status_valid",
        ),
        Index(
            "ix_unified_ai_reports_company_rec",
            "company_id",
            "audio_recording_id",
            "created_at",
        ),
    )


class AdminNotification(Base):
    """Company-isolated, deduplicated, privacy-safe administrator AI event notifications."""

    __tablename__ = "admin_notifications"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("companies.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    audio_recording_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("audio_recordings.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    pipeline_run_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("ai_pipeline_runs.id", ondelete="SET NULL"),
        nullable=True,
    )
    related_entity_type: Mapped[str | None] = mapped_column(String(48), nullable=True)
    related_entity_id: Mapped[str | None] = mapped_column(String(64), nullable=True)

    event_type: Mapped[str] = mapped_column(String(48), nullable=False, index=True)
    severity: Mapped[str] = mapped_column(
        String(16), nullable=False, default="INFO", server_default="INFO"
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    dedup_key: Mapped[str] = mapped_column(String(180), nullable=False)

    is_read: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false"), index=True
    )
    read_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    deep_link_path: Mapped[str | None] = mapped_column(String(255), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=text("now()"), index=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        onupdate=utc_now,
        server_default=text("now()"),
    )

    audio_recording: Mapped[AudioRecording | None] = relationship(
        back_populates="notifications"
    )

    __table_args__ = (
        CheckConstraint(
            "event_type IN ('AI_ANALYSIS_COMPLETED', 'HIGH_PRIORITY_FINDING', "
            "'PRICE_DISCREPANCY_ALERT', 'ADMIN_PROPERTY_CONFIRMATION_REQUIRED', "
            "'TRANSCRIPTION_QUALITY_WARNING', 'AI_PROCESSING_FAILURE', "
            "'RECORDING_RETRIEVAL_FAILURE')",
            name="admin_notifications_event_type_valid",
        ),
        CheckConstraint(
            "severity IN ('INFO', 'LOW', 'MEDIUM', 'HIGH')",
            name="admin_notifications_severity_valid",
        ),
        UniqueConstraint(
            "company_id",
            "dedup_key",
            name="uq_admin_notifications_company_dedup",
        ),
    )


class CompanyAiPreferences(Base):
    """Company-scoped automated AI pipeline & notification configuration."""

    __tablename__ = "company_ai_preferences"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("companies.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    auto_run_pipeline_on_manual_upload: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    auto_run_pipeline_on_authorized_ingestion: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    auto_generate_unified_report: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    auto_notify_on_completion: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    notify_only_high_priority_findings: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    max_active_pipelines_per_company: Mapped[int] = mapped_column(
        Integer, nullable=False, default=3, server_default=text("3")
    )
    updated_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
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
