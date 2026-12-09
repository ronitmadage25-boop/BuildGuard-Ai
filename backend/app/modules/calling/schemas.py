"""Pydantic schemas for office network verification, business calling, and recordings."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


NetworkType = Literal["OFFICE_STATIC_IP", "OFFICE_CIDR", "CORPORATE_VPN"]
ProviderMode = Literal["MOCK", "EXOTEL", "AUTHORIZED_DEVICE_SIM"]
RecordingChannels = Literal["single", "dual"]
NoticeMode = Literal[
    "IN_APP_ONLY",
    "EXOTEL_WAIT_URL",
    "EXOTEL_FLOW_GREETING",
    "DEVICE_IN_CALL_DISCLOSURE",
]


class OfficeNetworkCreateRequest(BaseModel):
    label: str = Field(min_length=2, max_length=120)
    cidr: str = Field(min_length=3, max_length=64)
    network_type: NetworkType = "OFFICE_STATIC_IP"
    notes: str | None = Field(default=None, max_length=500)
    is_active: bool = True


class OfficeNetworkUpdateRequest(BaseModel):
    label: str | None = Field(default=None, min_length=2, max_length=120)
    network_type: NetworkType | None = None
    notes: str | None = Field(default=None, max_length=500)
    is_active: bool | None = None


class OfficeNetworkResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    company_id: uuid.UUID
    label: str
    cidr: str
    network_type: str
    notes: str | None
    is_active: bool
    created_by_user_id: uuid.UUID | None
    created_at: datetime
    updated_at: datetime


class OfficeNetworkListResponse(BaseModel):
    items: list[OfficeNetworkResponse]
    your_detected_ip: str | None
    your_network_authorized: bool
    matched_network_label: str | None
    forwarded_header_ignored: bool
    ip_detection_note: str | None = None


class TelephonyConfigUpdateRequest(BaseModel):
    provider_name: ProviderMode = "MOCK"
    is_enabled: bool = True
    kyc_verified: bool = False
    caller_id_number: str | None = Field(default=None, max_length=32)
    account_sid_ref: str | None = Field(default=None, max_length=64)
    exotel_subdomain: str | None = Field(default=None, max_length=120)
    flow_app_id: str | None = Field(default=None, max_length=120)
    recording_enabled: bool = True
    recording_channels: RecordingChannels = "dual"
    recording_notice_mode: NoticeMode = "IN_APP_ONLY"
    recording_notice_text: str = Field(
        default=(
            "Notice: This business call with the sales representative is recorded for "
            "service quality and pricing accuracy."
        ),
        min_length=10,
        max_length=500,
    )
    retention_days: int = Field(default=180, ge=1, le=3650)

    @field_validator("recording_enabled")
    @classmethod
    def require_mandatory_recording(cls, val: bool) -> bool:
        if not val:
            raise ValueError(
                "Business call recording is mandatory and cannot be disabled."
            )
        return True


class EmployeePhoneReadinessItem(BaseModel):
    user_id: uuid.UUID
    full_name: str
    email: str
    role: str
    phone: str | None
    valid: bool
    reason: str | None = None


class TelephonyConfigResponse(BaseModel):
    company_id: uuid.UUID
    provider_name: str
    is_enabled: bool
    is_simulation_mode: bool
    kyc_verified: bool
    caller_id_number: str | None
    account_sid_ref: str | None
    exotel_subdomain: str
    flow_app_id: str | None
    recording_enabled: bool
    recording_channels: str
    recording_notice_mode: str
    recording_notice_text: str
    retention_days: int
    exotel_credentials_configured: bool
    exotel_caller_id_configured: bool
    webhook_security_configured: bool
    public_webhook_url_configured: bool = False
    provider_disclosure_configured: bool
    exotel_ready_for_production: bool
    device_sim_recording_mode: bool = False
    blocking_reasons: list[str]
    provider_notice_limitations: list[str]
    employee_phone_readiness: list[EmployeePhoneReadinessItem] = []
    updated_at: datetime | None = None


class EmployeeCallingSummaryItem(BaseModel):
    employee_id: uuid.UUID
    employee_name: str
    total_calls: int
    connected_calls: int
    failed_or_unanswered: int
    total_conversation_duration_seconds: int
    available_recordings: int


class CallingSummaryResponse(BaseModel):
    total_calls: int
    connected_calls: int
    failed_and_unanswered_calls: int
    total_conversation_duration_seconds: int
    total_duration_seconds: int
    available_recordings: int
    failed_recording_downloads: int
    simulated_calls: int
    real_calls: int
    employee_breakdown: list[EmployeeCallingSummaryItem]


class CallingEligibilityResponse(BaseModel):
    eligible: bool
    network_authorized: bool
    verified_client_ip: str | None
    matched_network_id: uuid.UUID | None
    matched_network_label: str | None
    forwarded_header_ignored: bool
    employee_phone_configured: bool
    customer_checked: bool
    customer_eligible: bool | None
    provider_name: str
    is_simulation_mode: bool
    device_sim_recording_mode: bool = False
    allows_in_app_sim_calling: bool = False
    calling_enabled: bool
    recording_notice_required: bool
    recording_notice_text: str
    consent_notice_mode: str
    network_scope_note: str
    reasons: list[str]


class BusinessCallInitiateRequest(BaseModel):
    customer_id: uuid.UUID
    lead_id: uuid.UUID | None = None
    property_unit_id: uuid.UUID | None = None
    idempotency_key: str | None = Field(default=None, min_length=4, max_length=128)
    recording_notice_acknowledged: bool = False
    recorder_ready: bool | None = None
    device_recorder_status: str | None = Field(default=None, max_length=64)


DeviceCallLifecycleStatus = Literal[
    "RINGING",
    "IN_PROGRESS",
    "COMPLETED",
    "BUSY",
    "NO_ANSWER",
    "FAILED",
    "CANCELED",
]


class DeviceCallStateUpdateRequest(BaseModel):
    status: DeviceCallLifecycleStatus
    duration_seconds: int | None = Field(default=None, ge=0, le=86400)
    conversation_duration_seconds: int | None = Field(default=None, ge=0, le=86400)
    failure_reason: str | None = Field(default=None, max_length=400)
    client_event_key: str | None = Field(default=None, min_length=4, max_length=128)
    device_info: str | None = Field(default=None, max_length=120)


class DeviceRecordingUploadResponse(BaseModel):
    call_id: uuid.UUID
    recording_id: uuid.UUID
    audio_recording_id: uuid.UUID | None = None
    pipeline_run_id: uuid.UUID | None = None
    deduplicated: bool = False
    recording_status: str
    pipeline_status: str | None = None
    sha256_checksum: str
    duration_seconds: float | None = None
    size_bytes: int | None = None
    message: str


class CallStatusEventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    event_source: str
    normalized_status: str
    raw_status: str | None
    sequence_applied: bool
    event_timestamp: datetime | None
    created_at: datetime


class CallRecordingSummaryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    business_call_id: uuid.UUID
    storage_backend: str
    mime_type: str | None
    size_bytes: int | None
    sha256_checksum: str | None
    duration_seconds: int | None
    recording_channels: str | None
    status: str
    download_attempts: int
    last_error: str | None
    retention_expires_at: datetime | None
    deleted_at: datetime | None
    deletion_reason: str | None
    transcription_status: str
    ai_analysis_status: str
    created_at: datetime
    updated_at: datetime


class BusinessCallResponse(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    employee_id: uuid.UUID
    employee_name: str | None = None
    customer_id: uuid.UUID
    customer_name: str | None = None
    lead_id: uuid.UUID | None
    property_unit_id: uuid.UUID | None
    idempotency_key: str | None
    provider_name: str
    is_simulated: bool
    provider_call_sid: str | None
    from_number_masked: str
    to_number_masked: str
    caller_id_number: str | None
    direction: str
    status: str
    recording_status: str
    consent_notice_status: str
    consent_notice_text: str | None
    salesperson_notice_acknowledged_at: datetime | None
    verified_network_id: uuid.UUID | None
    verified_client_ip: str | None
    network_verification_status: str
    provider_status_raw: str | None
    failure_reason: str | None
    duration_seconds: int | None
    conversation_duration_seconds: int | None
    deduplicated: bool = False
    simulation_disclaimer: str | None = None
    initiated_at: datetime
    answered_at: datetime | None
    ended_at: datetime | None
    created_at: datetime
    events: list[CallStatusEventResponse] = []
    recording: CallRecordingSummaryResponse | None = None
    ai_recording_id: uuid.UUID | None = None
    ai_business_status: str | None = None


class PaginatedBusinessCallsResponse(BaseModel):
    items: list[BusinessCallResponse]
    total: int
    page: int
    page_size: int


class CallRecordingDeleteRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=255)


class WebhookProcessResponse(BaseModel):
    status: str
    call_id: uuid.UUID | None = None
    normalized_status: str | None = None
    duplicate_ignored: bool = False
    sequence_applied: bool = True
    recording_status: str | None = None


class RetentionPurgeResponse(BaseModel):
    purged_count: int
    checked_before: datetime
