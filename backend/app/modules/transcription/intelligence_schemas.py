"""Pydantic v2 DTOs for Phase 6.5 Unified AI Pipeline, Intelligence Center, Reports, Notifications & Ingestion."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

PipelineOverallStatus = Literal[
    "NOT_STARTED",
    "QUEUED",
    "PROCESSING",
    "COMPLETED",
    "COMPLETED_WITH_WARNINGS",
    "NEEDS_ADMIN_INPUT",
    "FAILED",
    "CANCELLED",
]

PipelineStageName = Literal[
    "AUDIO_VALIDATION",
    "TRANSCRIPTION",
    "SPEAKER_DIARIZATION",
    "TRANSCRIPT_QUALITY",
    "CONVERSATION_ANALYSIS",
    "PROPERTY_MATCHING",
    "PRICE_VERIFICATION",
    "REPORT_GENERATION",
]

PipelineStageStatus = Literal[
    "PENDING",
    "QUEUED",
    "PROCESSING",
    "COMPLETED",
    "COMPLETED_WITH_WARNINGS",
    "NEEDS_ADMIN_INPUT",
    "REUSED_CACHED",
    "SKIPPED",
    "FAILED",
    "CANCELLED",
]

UnifiedFindingKind = Literal[
    "ANALYSIS_CONCERN",
    "PRICE_DISCREPANCY",
    "TRANSCRIPT_QUALITY",
    "ADDITIONAL_PARTICIPANT",
]

NotificationEventType = Literal[
    "AI_ANALYSIS_COMPLETED",
    "HIGH_PRIORITY_FINDING",
    "PRICE_DISCREPANCY_ALERT",
    "ADMIN_PROPERTY_CONFIRMATION_REQUIRED",
    "TRANSCRIPTION_QUALITY_WARNING",
    "AI_PROCESSING_FAILURE",
    "RECORDING_RETRIEVAL_FAILURE",
]


class PipelineStartRequest(BaseModel):
    requested_language: str = Field(default="auto", max_length=16)
    force_recompute: bool = False


class PipelineRetryRequest(BaseModel):
    stage_name: PipelineStageName | None = None


class PipelineStageResponse(BaseModel):
    id: uuid.UUID
    stage_name: PipelineStageName
    stage_order: int
    status: PipelineStageStatus
    depends_on_stages: list[str] = Field(default_factory=list)
    related_job_id: str | None = None
    related_job_type: str | None = None
    input_revision_ref: str | None = None
    output_revision_ref: str | None = None
    reused_from_cache: bool = False
    retry_count: int = 0
    warning_message: str | None = None
    error_message: str | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    duration_seconds: float | None = None


class AiPipelineRunResponse(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    audio_recording_id: uuid.UUID
    recording_title: str | None = None
    requested_by_user_id: uuid.UUID | None = None
    overall_status: PipelineOverallStatus
    current_stage: str
    completed_stages_count: int
    total_stages_count: int
    trigger_source: str
    requested_language: str
    force_recompute: bool
    retry_count: int
    is_stale: bool
    stale_reason: str | None = None
    error_stage: str | None = None
    error_message: str | None = None
    transcription_result_id: uuid.UUID | None = None
    diarization_result_id: uuid.UUID | None = None
    analysis_result_id: uuid.UUID | None = None
    price_verification_result_id: uuid.UUID | None = None
    unified_report_id: uuid.UUID | None = None
    queued_at: datetime
    started_at: datetime | None = None
    completed_at: datetime | None = None
    cancelled_at: datetime | None = None
    total_duration_seconds: float | None = None
    created_at: datetime
    updated_at: datetime
    stages: list[PipelineStageResponse] = Field(default_factory=list)


class UnifiedAiReportResponse(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    audio_recording_id: uuid.UUID
    pipeline_run_id: uuid.UUID | None = None
    report_version: int
    overall_status: str
    transcription_result_id: uuid.UUID | None = None
    diarization_result_id: uuid.UUID | None = None
    analysis_result_id: uuid.UUID | None = None
    price_verification_result_id: uuid.UUID | None = None
    is_stale: bool
    stale_reason: str | None = None
    generated_at: datetime
    payload: dict[str, Any] = Field(default_factory=dict)


class AdminNotificationResponse(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    audio_recording_id: uuid.UUID | None = None
    pipeline_run_id: uuid.UUID | None = None
    related_entity_type: str | None = None
    related_entity_id: str | None = None
    event_type: NotificationEventType
    severity: Literal["INFO", "LOW", "MEDIUM", "HIGH"]
    title: str
    message: str
    is_read: bool
    read_by_user_id: uuid.UUID | None = None
    read_at: datetime | None = None
    deep_link_path: str | None = None
    created_at: datetime


class PaginatedNotificationsResponse(BaseModel):
    items: list[AdminNotificationResponse] = Field(default_factory=list)
    total: int
    unread_count: int


class CompanyAiPreferencesResponse(BaseModel):
    company_id: uuid.UUID
    auto_run_pipeline_on_manual_upload: bool
    auto_run_pipeline_on_authorized_ingestion: bool
    auto_generate_unified_report: bool
    auto_notify_on_completion: bool
    notify_only_high_priority_findings: bool
    max_active_pipelines_per_company: int
    updated_at: datetime


class CompanyAiPreferencesUpdateRequest(BaseModel):
    auto_run_pipeline_on_manual_upload: bool | None = None
    auto_run_pipeline_on_authorized_ingestion: bool | None = None
    auto_generate_unified_report: bool | None = None
    auto_notify_on_completion: bool | None = None
    notify_only_high_priority_findings: bool | None = None
    max_active_pipelines_per_company: int | None = Field(default=None, ge=1, le=20)


class ChartCountItem(BaseModel):
    label: str
    count: int
    key: str | None = None


class ChartDateSeriesPoint(BaseModel):
    date: str
    recordings_analyzed: int = 0
    conversations_requiring_review: int = 0
    completed_reviews: int = 0
    price_discrepancies: int = 0
    policy_findings: int = 0


class RecentConversationInsightItem(BaseModel):
    recording_id: uuid.UUID
    business_call_id: uuid.UUID | None = None
    source_type: str
    is_simulated_call: bool = False
    title: str
    customer_id: uuid.UUID | None = None
    customer_name: str | None = None
    employee_id: uuid.UUID | None = None
    employee_name: str | None = None
    duration_seconds: float | None = None
    recorded_at: datetime | None = None
    short_summary: str | None = None
    business_status: str
    pending_findings_count: int = 0


class CustomerConversationInsightItem(BaseModel):
    recording_id: uuid.UUID
    business_call_id: uuid.UUID | None = None
    source_type: str
    is_simulated_call: bool = False
    customer_id: uuid.UUID | None = None
    customer_name: str | None = None
    employee_id: uuid.UUID | None = None
    employee_name: str | None = None
    recorded_at: datetime | None = None
    preferred_bhk: str | None = None
    mentioned_budget_inr: str | None = None
    mentioned_budget_text: str | None = None
    discussed_projects: list[str] = Field(default_factory=list)
    discussed_requirements: list[str] = Field(default_factory=list)
    follow_up_commitments: list[str] = Field(default_factory=list)
    booking_interest: bool = False
    site_visit_discussed: bool = False
    conversation_summary: str | None = None


class CustomerInsightsResponse(BaseModel):
    analyzed_conversations_count: int = 0
    conversations_with_requirements_count: int = 0
    conversations_with_budget_count: int = 0
    booking_or_site_visit_signals_count: int = 0
    configurations_distribution: list[ChartCountItem] = Field(default_factory=list)
    budget_ranges_distribution: list[ChartCountItem] = Field(default_factory=list)
    projects_distribution: list[ChartCountItem] = Field(default_factory=list)
    requirements_distribution: list[ChartCountItem] = Field(default_factory=list)
    items: list[CustomerConversationInsightItem] = Field(default_factory=list)
    advisory_note: str = (
        "Insights summarize statements extracted from analyzed conversations only and never modify customer records automatically."
    )


class StageDurationStat(BaseModel):
    stage_name: str
    average_duration_seconds: float
    sample_count: int


class EmployeeCallContextRow(BaseModel):
    employee_id: uuid.UUID
    employee_name: str
    recorded_calls_count: int
    pending_review_findings_count: int
    confirmed_findings_count: int


class UnifiedIntelligenceOverviewResponse(BaseModel):
    # Recording metrics (strictly recording-level counts)
    total_authorized_recordings: int
    analyzed_recordings: int
    no_concerns_detected_conversations: int = 0
    conversations_requiring_review: int = 0
    awaiting_analysis_recordings: int
    currently_processing_recordings: int
    completed_ai_reports: int
    needs_admin_input_recordings: int
    failed_pipeline_recordings: int
    quality_warning_recordings: int

    # Finding metrics (strictly distinct finding counts — never conflated with recordings)
    total_policy_concerns: int
    high_priority_findings: int
    pending_reviews: int
    confirmed_policy_concerns: int
    false_positive_findings: int
    resolved_findings: int

    # Price discrepancy metrics
    price_discrepancy_count: int
    verified_price_discrepancies: int
    unverified_price_discrepancies: int

    # Job totals
    completed_stage_jobs: int
    failed_stage_jobs: int
    unread_notifications_count: int

    # PostgreSQL-derived analytics series
    analysis_volume_series: list[ChartDateSeriesPoint] = Field(default_factory=list)
    findings_by_category: list[ChartCountItem] = Field(default_factory=list)
    review_status_distribution: list[ChartCountItem] = Field(default_factory=list)
    confirmed_vs_dismissed: list[ChartCountItem] = Field(default_factory=list)
    avg_duration_by_stage: list[StageDurationStat] = Field(default_factory=list)
    quality_issues_breakdown: list[ChartCountItem] = Field(default_factory=list)
    employee_context_counts: list[EmployeeCallContextRow] = Field(default_factory=list)
    recent_conversation_insights: list[RecentConversationInsightItem] = Field(
        default_factory=list
    )

    overview_disclaimer: str = (
        "All metrics reflect verified conversation records. Unprocessed, failed, or incomplete conversations are never counted as concern-free."
    )


class UnifiedFindingItemResponse(BaseModel):
    finding_uid: str
    source_kind: UnifiedFindingKind
    is_informational_indicator: bool
    recording_id: uuid.UUID
    business_call_id: uuid.UUID | None = None
    recording_title: str
    recording_source_type: str
    recorded_at: datetime | None = None
    customer_id: uuid.UUID | None = None
    customer_name: str | None = None
    employee_id: uuid.UUID | None = None
    employee_name: str | None = None
    project_id: uuid.UUID | None = None
    project_name: str | None = None
    property_unit_id: uuid.UUID | None = None
    property_unit_label: str | None = None

    entity_id: uuid.UUID
    category: str
    review_priority: str
    review_status: str
    exact_quote: str | None = None
    explanation: str
    surrounding_context: str | None = None
    alternative_interpretation: str | None = None
    recommended_action: str | None = None
    speaker_label: str | None = None
    verified_speaker_role: str | None = None
    speaker_attribution_status: str | None = None
    start_seconds: float | None = None
    end_seconds: float | None = None

    # Optional approved vs quoted breakdown
    approved_base_price_inr: str | None = None
    verified_charges_inr: str | None = None
    verified_taxes_inr: str | None = None
    authorized_discount_inr: str | None = None
    quoted_amount_inr: str | None = None
    expected_amount_inr: str | None = None
    unexplained_difference_inr: str | None = None
    variance_percentage: str | None = None
    pricing_version_used: int | None = None
    pricing_effective_at: datetime | None = None

    admin_review_notes: str | None = None
    reviewed_by_user_id: uuid.UUID | None = None
    reviewed_at: datetime | None = None
    created_at: datetime


class PaginatedUnifiedFindingsResponse(BaseModel):
    items: list[UnifiedFindingItemResponse] = Field(default_factory=list)
    total: int
    page: int
    page_size: int


class ProcessingQueueResponse(BaseModel):
    active_runs: list[AiPipelineRunResponse] = Field(default_factory=list)
    recent_runs: list[AiPipelineRunResponse] = Field(default_factory=list)
    queued_stage_jobs_count: int
    processing_stage_jobs_count: int
    failed_stage_jobs_count: int


class EngineAvailabilityStatus(BaseModel):
    name: str
    enabled: bool
    available: bool
    model_or_version: str
    detail: str


class WorkerStatusSnapshot(BaseModel):
    worker_kind: str
    status: Literal["ACTIVE", "RECENT", "IDLE", "STALE_OR_OFFLINE"]
    last_heartbeat_at: datetime | None = None
    queued_count: int
    processing_count: int
    failed_count: int


class AiSystemStatusResponse(BaseModel):
    overall_health: Literal["HEALTHY", "DEGRADED"]
    engines: list[EngineAvailabilityStatus] = Field(default_factory=list)
    workers: list[WorkerStatusSnapshot] = Field(default_factory=list)
    total_queue_length: int
    failed_jobs_total: int
    last_successful_processing_at: datetime | None = None
    preferences: CompanyAiPreferencesResponse
    security_posture_note: str = (
        "All AI inference executes strictly locally on loopback/CPU. Credentials, HF tokens, raw secrets, "
        "and private transcripts are excluded from diagnostic responses."
    )


class AuthorizedRecordingIngestionResponse(BaseModel):
    recording_id: uuid.UUID
    deduplicated: bool
    source_type: str
    ingestion_provider: str
    external_recording_id: str
    pipeline_run: AiPipelineRunResponse | None = None
    message: str
