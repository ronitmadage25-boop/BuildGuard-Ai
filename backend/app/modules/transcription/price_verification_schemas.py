"""Pydantic schemas for Phase 6.4 Database-Grounded Property Price Verification."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

from app.modules.transcription.analysis_schemas import (
    ConversationAnalysisFindingResponse,
)

PriceVerificationOutcome = Literal[
    "PRICE_MATCHED",
    "POTENTIAL_OVERQUOTE",
    "POTENTIAL_UNAUTHORIZED_DISCOUNT",
    "UNVERIFIED_ADDITIONAL_CHARGE",
    "AMBIGUOUS_PROPERTY",
    "INSUFFICIENT_PRICE_EVIDENCE",
    "HISTORICAL_PRICE_UNAVAILABLE",
    "NON_COMPARABLE_AMOUNTS",
    "NEEDS_ADMIN_VERIFICATION",
]

PropertyMatchStatus = Literal[
    "EXACT_MATCH",
    "ADMIN_VERIFIED_MATCH",
    "MULTIPLE_CANDIDATES",
    "NO_MATCH",
    "INSUFFICIENT_INFORMATION",
]

PriceFindingReviewStatus = Literal[
    "PENDING_REVIEW",
    "CONFIRMED_PRICE_DISCREPANCY",
    "AUTHORIZED_DIFFERENCE",
    "FALSE_POSITIVE",
    "INSUFFICIENT_EVIDENCE",
    "RESOLVED",
]

VerificationPriority = Literal["NONE", "LOW", "MEDIUM", "HIGH"]
VerificationJobState = Literal["NOT_STARTED", "QUEUED", "PROCESSING", "COMPLETED", "FAILED"]


class PriceVerificationStartRequest(BaseModel):
    use_cached_analysis: bool = True
    comparison_date_override: datetime | None = None


class PropertyMatchConfirmRequest(BaseModel):
    property_unit_id: uuid.UUID
    match_id: uuid.UUID | None = None
    comparison_date_override: datetime | None = None


class MonetaryStatementCorrectionRequest(BaseModel):
    admin_verified_amount_inr: Decimal | None = Field(default=None, ge=Decimal("0.00"))
    admin_verified_classification: str | None = Field(default=None, max_length=48)
    is_excluded_from_comparison: bool = False
    correction_notes: str | None = Field(default=None, max_length=1000)


class PriceFindingReviewUpdateRequest(BaseModel):
    review_status: PriceFindingReviewStatus
    admin_review_notes: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def _require_notes_for_significant_decisions(self) -> "PriceFindingReviewUpdateRequest":
        if self.review_status in ("CONFIRMED_PRICE_DISCREPANCY", "AUTHORIZED_DIFFERENCE"):
            if not self.admin_review_notes or len(self.admin_review_notes.strip()) < 3:
                raise ValueError(
                    "Administrator review notes (at least 3 characters) are required when confirming a discrepancy or authorizing a price difference."
                )
        return self


class PropertyPriceVerificationJobResponse(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    audio_recording_id: uuid.UUID
    conversation_analysis_result_id: uuid.UUID | None = None
    transcription_result_id: uuid.UUID | None = None
    requested_by_user_id: uuid.UUID | None = None
    status: str
    attempt_number: int
    max_attempts: int
    worker_id: str | None = None
    error_message: str | None = None
    queued_at: datetime
    started_at: datetime | None = None
    heartbeat_at: datetime | None = None
    completed_at: datetime | None = None
    processing_duration_seconds: float | None = None
    created_at: datetime
    updated_at: datetime


class PriceVerificationPropertyMatchResponse(BaseModel):
    id: uuid.UUID
    verification_result_id: uuid.UUID
    audio_recording_id: uuid.UUID
    project_id: uuid.UUID | None = None
    property_unit_id: uuid.UUID | None = None
    matched_project_name: str | None = None
    matched_project_code: str | None = None
    matched_wing_name: str | None = None
    matched_wing_code: str | None = None
    matched_floor_number: int | None = None
    matched_unit_number: str | None = None
    matched_property_type: str | None = None
    matched_carpet_area_sqft: str | None = None
    match_status: PropertyMatchStatus
    match_method: str
    is_admin_confirmed: bool
    admin_confirmed_by_user_id: uuid.UUID | None = None
    admin_confirmed_at: datetime | None = None
    discussed_project_name: str | None = None
    discussed_project_code: str | None = None
    discussed_wing_or_tower: str | None = None
    discussed_floor_number: str | None = None
    discussed_unit_number: str | None = None
    discussed_configuration: str | None = None
    discussed_carpet_area: str | None = None
    candidate_units: list[dict[str, Any]] = Field(default_factory=list)
    matching_evidence: list[str] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class ExtractedMonetaryStatementResponse(BaseModel):
    id: uuid.UUID
    verification_result_id: uuid.UUID
    audio_recording_id: uuid.UUID
    property_match_id: uuid.UUID | None = None
    speaker_label: str
    verified_speaker_role: str | None = None
    evidence_segment_ids: list[str] = Field(default_factory=list)
    evidence_segment_indices: list[int] = Field(default_factory=list)
    start_seconds: float
    end_seconds: float
    exact_quote: str
    raw_amount_text: str
    currency: str
    normalized_amount_inr: str | None = None
    range_min_inr: str | None = None
    range_max_inr: str | None = None
    parsed_unit_scale: str | None = None
    classification: str
    recipient_or_purpose: str | None = None
    context_note: str
    is_negated_or_hypothetical: bool
    is_corrupted_or_uncertain: bool
    uncertainty_reason: str | None = None
    admin_verified_amount_inr: str | None = None
    admin_verified_classification: str | None = None
    is_excluded_from_comparison: bool
    corrected_by_user_id: uuid.UUID | None = None
    corrected_at: datetime | None = None
    correction_notes: str | None = None
    effective_amount_inr: str | None = None
    effective_classification: str
    created_at: datetime
    updated_at: datetime


class PriceVerificationFindingResponse(BaseModel):
    id: uuid.UUID
    verification_result_id: uuid.UUID
    audio_recording_id: uuid.UUID
    property_match_id: uuid.UUID | None = None
    monetary_statement_id: uuid.UUID | None = None
    linked_analysis_finding_id: uuid.UUID | None = None
    property_unit_id: uuid.UUID | None = None
    property_display_label: str | None = None
    pricing_history_id: uuid.UUID | None = None
    pricing_version_used: int | None = None
    pricing_effective_at: datetime | None = None
    approved_base_price: str | None = None
    verified_additional_charges: str | None = None
    verified_applicable_taxes: str | None = None
    verified_authorized_discount: str | None = None
    expected_deal_value: str | None = None
    quoted_amount: str | None = None
    unexplained_difference: str | None = None
    variance_percentage: str | None = None
    currency: str
    outcome: PriceVerificationOutcome
    review_priority: Literal["LOW", "MEDIUM", "HIGH"]
    evidence_segment_ids: list[str] = Field(default_factory=list)
    evidence_segment_indices: list[int] = Field(default_factory=list)
    exact_quote: str | None = None
    speaker_label: str | None = None
    verified_speaker_role: str | None = None
    start_seconds: float | None = None
    end_seconds: float | None = None
    explanation: str
    legitimate_interpretations: list[str] = Field(default_factory=list)
    booking_id: uuid.UUID | None = None
    booking_variance_note: str | None = None
    review_status: PriceFindingReviewStatus
    reviewed_by_user_id: uuid.UUID | None = None
    reviewed_at: datetime | None = None
    admin_review_notes: str | None = None
    created_at: datetime
    updated_at: datetime


class PriceVerificationResultResponse(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    audio_recording_id: uuid.UUID
    verification_job_id: uuid.UUID
    analysis_result_id: uuid.UUID | None = None
    transcription_result_id: uuid.UUID | None = None
    diarization_result_id: uuid.UUID | None = None
    overall_outcome: PriceVerificationOutcome
    matching_status: PropertyMatchStatus
    review_priority: VerificationPriority
    comparison_date_used: datetime | None = None
    comparison_date_source: str
    property_inventory_count_snapshot: int
    limitations: list[str] = Field(default_factory=list)
    summary: dict[str, Any] = Field(default_factory=dict)
    is_stale: bool
    stale_reason: str | None = None
    human_verification_notice: str = (
        "Database-grounded price verification compares extracted transcript figures against PostgreSQL approved property pricing. "
        "Variance alone never confirms fraud and never alters approved prices, bookings, or employee records automatically."
    )
    created_at: datetime
    updated_at: datetime
    property_matches: list[PriceVerificationPropertyMatchResponse] = Field(default_factory=list)
    monetary_statements: list[ExtractedMonetaryStatementResponse] = Field(default_factory=list)
    findings: list[PriceVerificationFindingResponse] = Field(default_factory=list)


class RecordingPriceVerificationWorkspaceResponse(BaseModel):
    audio_recording_id: uuid.UUID
    price_verification_enabled: bool
    status: VerificationJobState
    is_stale: bool = False
    stale_reason: str | None = None
    inventory_unit_count: int = 0
    company_units_preview: list[dict[str, Any]] = Field(default_factory=list)
    latest_job: PropertyPriceVerificationJobResponse | None = None
    latest_result: PriceVerificationResultResponse | None = None
    linked_analysis_findings: list[ConversationAnalysisFindingResponse] = Field(
        default_factory=list
    )
