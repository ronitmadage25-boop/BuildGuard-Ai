"""PostgreSQL models for authorized office networks, business calls, events, and recordings."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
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


class AuthorizedOfficeNetwork(Base):
    """Company-approved public IP addresses, CIDRs, or VPN egress gateways for calling."""

    __tablename__ = "authorized_office_networks"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("companies.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    label: Mapped[str] = mapped_column(String(120), nullable=False)
    cidr: Mapped[str] = mapped_column(String(64), nullable=False)
    network_type: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="OFFICE_STATIC_IP",
        server_default="OFFICE_STATIC_IP",
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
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

    __table_args__ = (
        UniqueConstraint(
            "company_id", "cidr", name="uq_authorized_office_networks_company_cidr"
        ),
        CheckConstraint(
            "network_type IN ('OFFICE_STATIC_IP', 'OFFICE_CIDR', 'CORPORATE_VPN')",
            name="authorized_office_networks_type_valid",
        ),
        Index(
            "ix_authorized_office_networks_company_active",
            "company_id",
            "is_active",
        ),
    )


class TelephonyProviderConfig(Base):
    """Non-secret company-level telephony routing, consent, and retention settings."""

    __tablename__ = "telephony_provider_configs"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("companies.id", ondelete="RESTRICT"),
        nullable=False,
        unique=True,
    )
    provider_name: Mapped[str] = mapped_column(
        String(32), nullable=False, default="MOCK", server_default="MOCK"
    )
    is_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    kyc_verified: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    caller_id_number: Mapped[str | None] = mapped_column(String(32), nullable=True)
    account_sid_ref: Mapped[str | None] = mapped_column(String(64), nullable=True)
    exotel_subdomain: Mapped[str | None] = mapped_column(String(120), nullable=True)
    flow_app_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    recording_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    recording_channels: Mapped[str] = mapped_column(
        String(16), nullable=False, default="dual", server_default="dual"
    )
    recording_notice_mode: Mapped[str] = mapped_column(
        String(40),
        nullable=False,
        default="IN_APP_ONLY",
        server_default="IN_APP_ONLY",
    )
    recording_notice_text: Mapped[str] = mapped_column(
        String(500),
        nullable=False,
        default=(
            "Notice: This business call with the sales representative is recorded for "
            "service quality and pricing accuracy."
        ),
    )
    retention_days: Mapped[int] = mapped_column(
        Integer, nullable=False, default=180, server_default="180"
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

    __table_args__ = (
        CheckConstraint(
            "provider_name IN ('MOCK', 'EXOTEL', 'AUTHORIZED_DEVICE_SIM')",
            name="telephony_provider_configs_provider_valid",
        ),
        CheckConstraint(
            "recording_channels IN ('single', 'dual')",
            name="telephony_provider_configs_channels_valid",
        ),
        CheckConstraint(
            "recording_notice_mode IN ('IN_APP_ONLY', 'EXOTEL_WAIT_URL', 'EXOTEL_FLOW_GREETING', 'DEVICE_IN_CALL_DISCLOSURE')",
            name="telephony_provider_configs_notice_mode_valid",
        ),
        CheckConstraint(
            "retention_days >= 1 AND retention_days <= 3650",
            name="telephony_provider_configs_retention_valid",
        ),
    )


class BusinessCall(Base):
    """Server-initiated Click-to-Call record scoped strictly to one company."""

    __tablename__ = "business_calls"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("companies.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    employee_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    customer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("customers.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    lead_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("leads.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    property_unit_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("property_units.id", ondelete="SET NULL"),
        nullable=True,
    )
    idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    provider_name: Mapped[str] = mapped_column(String(32), nullable=False)
    is_simulated: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    provider_call_sid: Mapped[str | None] = mapped_column(
        String(128), nullable=True, index=True
    )
    from_number: Mapped[str] = mapped_column(String(32), nullable=False)
    to_number: Mapped[str] = mapped_column(String(32), nullable=False)
    caller_id_number: Mapped[str | None] = mapped_column(String(32), nullable=True)
    direction: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="OUTBOUND_BRIDGE",
        server_default="OUTBOUND_BRIDGE",
    )
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="INITIATED", server_default="INITIATED"
    )
    recording_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="PENDING", server_default="PENDING"
    )
    consent_notice_status: Mapped[str] = mapped_column(
        String(40),
        nullable=False,
        default="IN_APP_ACKNOWLEDGED",
        server_default="IN_APP_ACKNOWLEDGED",
    )
    consent_notice_text: Mapped[str | None] = mapped_column(String(500), nullable=True)
    salesperson_notice_acknowledged_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    verified_network_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("authorized_office_networks.id", ondelete="SET NULL"),
        nullable=True,
    )
    verified_client_ip: Mapped[str | None] = mapped_column(String(64), nullable=True)
    network_verification_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="VERIFIED_OFFICE_IP",
        server_default="VERIFIED_OFFICE_IP",
    )
    provider_status_raw: Mapped[str | None] = mapped_column(String(64), nullable=True)
    failure_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    duration_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    conversation_duration_seconds: Mapped[int | None] = mapped_column(
        Integer, nullable=True
    )
    initiated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=text("now()")
    )
    answered_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    ended_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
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

    events: Mapped[list["CallStatusEvent"]] = relationship(
        back_populates="business_call", order_by="CallStatusEvent.created_at.asc()"
    )
    recording: Mapped["CallRecording | None"] = relationship(
        back_populates="business_call", uselist=False
    )

    __table_args__ = (
        UniqueConstraint(
            "company_id",
            "idempotency_key",
            name="uq_business_calls_company_idempotency",
        ),
        UniqueConstraint(
            "provider_name",
            "provider_call_sid",
            name="uq_business_calls_provider_sid",
        ),
        CheckConstraint(
            "provider_name IN ('MOCK', 'EXOTEL', 'AUTHORIZED_DEVICE_SIM')",
            name="business_calls_provider_valid",
        ),
        CheckConstraint(
            "status IN ('INITIATED', 'QUEUED', 'RINGING', 'SALESPERSON_ANSWERED', "
            "'IN_PROGRESS', 'COMPLETED', 'BUSY', 'NO_ANSWER', 'FAILED', 'CANCELED')",
            name="business_calls_status_valid",
        ),
        CheckConstraint(
            "recording_status IN ('NONE', 'PENDING', 'PROVIDER_READY', "
            "'DOWNLOADING', 'STORED', 'FAILED_DOWNLOAD', 'DELETED')",
            name="business_calls_recording_status_valid",
        ),
        CheckConstraint(
            "consent_notice_status IN ('IN_APP_ACKNOWLEDGED', "
            "'PROVIDER_PROMPT_CONFIGURED', 'PROVIDER_PROMPT_UNVERIFIED', 'NOT_APPLICABLE')",
            name="business_calls_consent_status_valid",
        ),
        CheckConstraint(
            "network_verification_status IN ('VERIFIED_OFFICE_IP', 'VERIFIED_PROXY_IP')",
            name="business_calls_network_status_valid",
        ),
        Index(
            "ix_business_calls_company_employee_created",
            "company_id",
            "employee_id",
            "created_at",
        ),
        Index(
            "ix_business_calls_company_customer_created",
            "company_id",
            "customer_id",
            "created_at",
        ),
        Index("ix_business_calls_company_status", "company_id", "status"),
    )


class CallStatusEvent(Base):
    """Immutable lifecycle and webhook event log for call status synchronization."""

    __tablename__ = "call_status_events"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("companies.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    business_call_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("business_calls.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    provider_name: Mapped[str] = mapped_column(String(32), nullable=False)
    provider_call_sid: Mapped[str | None] = mapped_column(String(128), nullable=True)
    event_key: Mapped[str] = mapped_column(String(128), nullable=False)
    event_source: Mapped[str] = mapped_column(String(32), nullable=False)
    normalized_status: Mapped[str] = mapped_column(String(32), nullable=False)
    raw_status: Mapped[str | None] = mapped_column(String(64), nullable=True)
    event_timestamp: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    sequence_applied: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    payload_json: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=text("now()")
    )

    business_call: Mapped[BusinessCall] = relationship(back_populates="events")

    __table_args__ = (
        UniqueConstraint(
            "business_call_id",
            "event_key",
            name="uq_call_status_events_call_event_key",
        ),
        CheckConstraint(
            "event_source IN ('INITIATE_RESPONSE', 'WEBHOOK', 'PROVIDER_SYNC', 'MOCK_SIMULATION', 'DEVICE_CLIENT_REPORT')",
            name="call_status_events_source_valid",
        ),
        Index(
            "ix_call_status_events_company_call_created",
            "company_id",
            "business_call_id",
            "created_at",
        ),
    )


class CallRecording(Base):
    """Private recording binary reference, checksum, retention policy, and Phase 6 status."""

    __tablename__ = "call_recordings"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("companies.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    business_call_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("business_calls.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    storage_backend: Mapped[str] = mapped_column(
        String(32), nullable=False, default="local", server_default="local"
    )
    object_key: Mapped[str | None] = mapped_column(String(500), nullable=True)
    mime_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    size_bytes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    sha256_checksum: Mapped[str | None] = mapped_column(String(64), nullable=True)
    duration_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    recording_channels: Mapped[str | None] = mapped_column(String(16), nullable=True)
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="PENDING", server_default="PENDING"
    )
    provider_recording_url_redacted: Mapped[str | None] = mapped_column(
        String(500), nullable=True
    )
    download_attempts: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    last_error: Mapped[str | None] = mapped_column(String(500), nullable=True)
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

    # Phase 6 preparation metadata only — no transcription or AI executed in Phase 5.
    transcription_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="PENDING_PHASE_6",
        server_default="PENDING_PHASE_6",
    )
    ai_analysis_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="PENDING_PHASE_6",
        server_default="PENDING_PHASE_6",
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

    business_call: Mapped[BusinessCall] = relationship(back_populates="recording")

    __table_args__ = (
        CheckConstraint(
            "status IN ('PENDING', 'AVAILABLE', 'FAILED_DOWNLOAD', 'DELETED')",
            name="call_recordings_status_valid",
        ),
        CheckConstraint(
            "transcription_status IN ('PENDING_PHASE_6', 'NOT_APPLICABLE', 'QUEUED', 'PROCESSING', 'COMPLETED', 'FAILED')",
            name="call_recordings_transcription_status_valid",
        ),
        CheckConstraint(
            "ai_analysis_status IN ('PENDING_PHASE_6', 'NOT_APPLICABLE', 'QUEUED', 'PROCESSING', 'COMPLETED', 'FAILED')",
            name="call_recordings_ai_status_valid",
        ),
        Index("ix_call_recordings_company_status", "company_id", "status"),
    )
