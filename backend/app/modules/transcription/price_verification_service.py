"""Phase 6.4 Database-Grounded Property Price Verification Service & Durable Worker Helpers."""

from __future__ import annotations

import logging
import re
import time
import uuid
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import and_, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.config import Settings
from app.modules.audit.service import record_audit_log
from app.modules.bookings.models import Booking
from app.modules.calling.models import BusinessCall
from app.modules.identity.models import User
from app.modules.inventory.models import (
    Project,
    ProjectFloor,
    ProjectWing,
    PropertyPriceHistory,
    PropertyUnit,
)
from app.modules.transcription.analysis_engine import (
    ConversationAnalysisEngineProtocol,
    MONETARY_CLASSIFICATIONS,
    get_default_analysis_engine,
)
from app.modules.transcription.analysis_rules import extract_rule_candidates
from app.modules.transcription.analysis_service import (
    _assemble_analysis_input_segments,
    _finding_to_schema as _analysis_finding_to_schema,
)
from app.modules.transcription.currency_normalizer import (
    normalize_indian_currency_text,
)
from app.modules.transcription.models import (
    AudioRecording,
    ConversationAnalysisFinding,
    ConversationAnalysisJob,
    ConversationAnalysisResult,
    ExtractedMonetaryStatement,
    PriceVerificationFinding,
    PriceVerificationPropertyMatch,
    PriceVerificationResult,
    PropertyPriceVerificationJob,
    SpeakerDiarizationResult,
    TranscriptCorrection,
    TranscriptionResult,
    utc_now,
)
from app.modules.transcription.price_verification_engine import (
    COMPARABLE_QUOTE_CLASSES,
    EvaluatedDiscrepancyData,
    HistoricalPriceSnapshot,
    NormalizedStatementInput,
    PropertyMatchEvaluation,
    evaluate_price_comparisons,
    extract_deterministic_property_clues,
    load_company_unit_catalog,
    match_properties_for_recording,
    resolve_historical_pricing,
)
from app.modules.transcription.price_verification_schemas import (
    ExtractedMonetaryStatementResponse,
    MonetaryStatementCorrectionRequest,
    PriceFindingReviewUpdateRequest,
    PriceVerificationFindingResponse,
    PriceVerificationPropertyMatchResponse,
    PriceVerificationResultResponse,
    PriceVerificationStartRequest,
    PropertyMatchConfirmRequest,
    PropertyPriceVerificationJobResponse,
    RecordingPriceVerificationWorkspaceResponse,
)
from app.modules.transcription.transcript_quality import (
    AnalysisInputSegment,
    validate_transcript_quality,
)

logger = logging.getLogger(__name__)

# Fallback deterministic scan for Indian monetary figures if Qwen3 missed one or cached analysis predated Phase 6.4
_DETERMINISTIC_CURRENCY_RE = re.compile(
    r"(?:(?:₹|rs\.?|inr)\s*\d[\d,]*(?:\.\d+)?(?:\s*(?:lakh|lakhs|lac|lacs|cr|crore|crores|thousand|k|l)\b)?|"
    r"(?<![A-Za-z0-9-])\d[\d,]*(?:\.\d+)?\s*(?:(?:lakh|lakhs|lac|lacs|cr|crore|crores|thousand|k|l)\b|हजार|हज़ार|लाख|करोड़|करोड|कोटी)|"
    r"(?:सवा|डेढ़|डेढ|दीड|ढाई|अडीच|साडे|साढ़े|पचास|पन्नास|साठ|पैंतालीस|पंचेचाळीस|बावन|बावन्न|एक|दो|दोन|तीन|चार|पांच|पाच|दस|दहा|बीस|वीस|तीस|चालीस|चाळीस|सत्तर|पचहत्तर|अस्सी|नब्बे)\s+"
    r"(?:[\w\u0900-\u097F]+\s+)?(?:लाख|लक्ष|करोड़|करोड|कोटी|कोटि|हजार|हज़ार|hazar\b|lakh\b|crore\b))",
    re.IGNORECASE,
)

_BUDGET_HINT_RE = re.compile(r"(\bbudget\b|\bafford\b|बजट|बजेट)", re.IGNORECASE)
_QUESTION_HINT_RE = re.compile(r"(\?|\bis\s+it\b|\bkya\s+rate\b|\bkitne\s+ka\b)", re.IGNORECASE)
_PERSONAL_HINT_RE = re.compile(
    r"(personal\s+(?:upi|account|gpay|phonepe)|पर्सनल|वैयक्तिक|mere\s+account)",
    re.IGNORECASE,
)
_OFFICIAL_HINT_RE = re.compile(
    r"(official\s+(?:price|rate|escrow|builder)|approved\s+price|अधिकृत|ऑफिशियल)",
    re.IGNORECASE,
)
_DISCOUNT_HINT_RE = re.compile(r"(discount|waive|concession|छूट|सवलत)", re.IGNORECASE)
_CHARGE_HINT_RE = re.compile(
    r"(parking|registration|stamp\s+duty|gst|tax|maintenance|पार्किंग|मेंटीनेन्स)",
    re.IGNORECASE,
)
_TOKEN_HINT_RE = re.compile(r"(token|booking\s+amount|advance\s+token|टोकन)", re.IGNORECASE)
_NEGATED_QUOTE_RE = re.compile(
    r"(\b(?:do\s+not|don'?t|never|hypothetically|suppose|example|used\s+to\s+be|last\s+year)\b|मत\s+भेज|पाठवू\s+नका)",
    re.IGNORECASE,
)


def _sanitized_error(exc: Exception) -> str:
    cleaned = " ".join((str(exc).strip() or exc.__class__.__name__).split())
    return cleaned[:950]


def _job_to_schema(job: PropertyPriceVerificationJob) -> PropertyPriceVerificationJobResponse:
    return PropertyPriceVerificationJobResponse(
        id=job.id,
        company_id=job.company_id,
        audio_recording_id=job.audio_recording_id,
        conversation_analysis_result_id=job.conversation_analysis_result_id,
        transcription_result_id=job.transcription_result_id,
        requested_by_user_id=job.requested_by_user_id,
        status=job.status,
        attempt_number=job.attempt_number,
        max_attempts=job.max_attempts,
        worker_id=job.worker_id,
        error_message=job.error_message,
        queued_at=job.queued_at,
        started_at=job.started_at,
        heartbeat_at=job.heartbeat_at,
        completed_at=job.completed_at,
        processing_duration_seconds=job.processing_duration_seconds,
        created_at=job.created_at,
        updated_at=job.updated_at,
    )


def _match_to_schema(
    m: PriceVerificationPropertyMatch,
    *,
    units_by_id: dict[uuid.UUID, tuple[PropertyUnit, Project, ProjectWing, ProjectFloor]],
) -> PriceVerificationPropertyMatchResponse:
    matched_tuple = units_by_id.get(m.property_unit_id) if m.property_unit_id else None
    return PriceVerificationPropertyMatchResponse(
        id=m.id,
        verification_result_id=m.verification_result_id,
        audio_recording_id=m.audio_recording_id,
        project_id=m.project_id,
        property_unit_id=m.property_unit_id,
        matched_project_name=matched_tuple[1].name if matched_tuple else None,
        matched_project_code=matched_tuple[1].code if matched_tuple else None,
        matched_wing_name=matched_tuple[2].name if matched_tuple else None,
        matched_wing_code=matched_tuple[2].code if matched_tuple else None,
        matched_floor_number=matched_tuple[3].floor_number if matched_tuple else None,
        matched_unit_number=matched_tuple[0].unit_number if matched_tuple else None,
        matched_property_type=matched_tuple[0].property_type if matched_tuple else None,
        matched_carpet_area_sqft=str(matched_tuple[0].carpet_area_sqft)
        if matched_tuple
        else None,
        match_status=m.match_status,  # type: ignore[arg-type]
        match_method=m.match_method,
        is_admin_confirmed=m.is_admin_confirmed,
        admin_confirmed_by_user_id=m.admin_confirmed_by_user_id,
        admin_confirmed_at=m.admin_confirmed_at,
        discussed_project_name=m.discussed_project_name,
        discussed_project_code=m.discussed_project_code,
        discussed_wing_or_tower=m.discussed_wing_or_tower,
        discussed_floor_number=m.discussed_floor_number,
        discussed_unit_number=m.discussed_unit_number,
        discussed_configuration=m.discussed_configuration,
        discussed_carpet_area=m.discussed_carpet_area,
        candidate_units=list(m.candidate_units_json or []),
        matching_evidence=list(m.matching_evidence_json or []),
        created_at=m.created_at,
        updated_at=m.updated_at,
    )


def _statement_to_schema(
    st: ExtractedMonetaryStatement,
) -> ExtractedMonetaryStatementResponse:
    eff_amt = (
        st.admin_verified_amount_inr
        if st.admin_verified_amount_inr is not None
        else st.normalized_amount_inr
    )
    eff_cls = st.admin_verified_classification or st.classification
    return ExtractedMonetaryStatementResponse(
        id=st.id,
        verification_result_id=st.verification_result_id,
        audio_recording_id=st.audio_recording_id,
        property_match_id=st.property_match_id,
        speaker_label=st.speaker_label,
        verified_speaker_role=st.verified_speaker_role,
        evidence_segment_ids=list(st.evidence_segment_ids_json or []),
        evidence_segment_indices=list(st.evidence_segment_indices_json or []),
        start_seconds=st.start_seconds,
        end_seconds=st.end_seconds,
        exact_quote=st.exact_quote,
        raw_amount_text=st.raw_amount_text,
        currency=st.currency,
        normalized_amount_inr=str(st.normalized_amount_inr)
        if st.normalized_amount_inr is not None
        else None,
        range_min_inr=str(st.range_min_inr) if st.range_min_inr is not None else None,
        range_max_inr=str(st.range_max_inr) if st.range_max_inr is not None else None,
        parsed_unit_scale=st.parsed_unit_scale,
        classification=st.classification,
        recipient_or_purpose=st.recipient_or_purpose,
        context_note=st.context_note,
        is_negated_or_hypothetical=st.is_negated_or_hypothetical,
        is_corrupted_or_uncertain=st.is_corrupted_or_uncertain,
        uncertainty_reason=st.uncertainty_reason,
        admin_verified_amount_inr=str(st.admin_verified_amount_inr)
        if st.admin_verified_amount_inr is not None
        else None,
        admin_verified_classification=st.admin_verified_classification,
        is_excluded_from_comparison=st.is_excluded_from_comparison,
        corrected_by_user_id=st.corrected_by_user_id,
        corrected_at=st.corrected_at,
        correction_notes=st.correction_notes,
        effective_amount_inr=str(eff_amt) if eff_amt is not None else None,
        effective_classification=eff_cls,
        created_at=st.created_at,
        updated_at=st.updated_at,
    )


def _finding_to_schema(
    f: PriceVerificationFinding,
    *,
    units_by_id: dict[uuid.UUID, tuple[PropertyUnit, Project, ProjectWing, ProjectFloor]],
) -> PriceVerificationFindingResponse:
    matched_tuple = units_by_id.get(f.property_unit_id) if f.property_unit_id else None
    disp_label = (
        f"{matched_tuple[1].name} · {matched_tuple[2].code} · Unit {matched_tuple[0].unit_number} ({matched_tuple[0].property_type})"
        if matched_tuple
        else None
    )
    return PriceVerificationFindingResponse(
        id=f.id,
        verification_result_id=f.verification_result_id,
        audio_recording_id=f.audio_recording_id,
        property_match_id=f.property_match_id,
        monetary_statement_id=f.monetary_statement_id,
        linked_analysis_finding_id=f.linked_analysis_finding_id,
        property_unit_id=f.property_unit_id,
        property_display_label=disp_label,
        pricing_history_id=f.pricing_history_id,
        pricing_version_used=f.pricing_version_used,
        pricing_effective_at=f.pricing_effective_at,
        approved_base_price=str(f.approved_base_price)
        if f.approved_base_price is not None
        else None,
        verified_additional_charges=str(f.verified_additional_charges)
        if f.verified_additional_charges is not None
        else None,
        verified_applicable_taxes=str(f.verified_applicable_taxes)
        if f.verified_applicable_taxes is not None
        else None,
        verified_authorized_discount=str(f.verified_authorized_discount)
        if f.verified_authorized_discount is not None
        else None,
        expected_deal_value=str(f.expected_deal_value)
        if f.expected_deal_value is not None
        else None,
        quoted_amount=str(f.quoted_amount) if f.quoted_amount is not None else None,
        unexplained_difference=str(f.unexplained_difference)
        if f.unexplained_difference is not None
        else None,
        variance_percentage=str(f.variance_percentage)
        if f.variance_percentage is not None
        else None,
        currency=f.currency,
        outcome=f.outcome,  # type: ignore[arg-type]
        review_priority=f.review_priority,  # type: ignore[arg-type]
        evidence_segment_ids=list(f.evidence_segment_ids_json or []),
        evidence_segment_indices=list(f.evidence_segment_indices_json or []),
        exact_quote=f.exact_quote,
        speaker_label=f.speaker_label,
        verified_speaker_role=f.verified_speaker_role,
        start_seconds=f.start_seconds,
        end_seconds=f.end_seconds,
        explanation=f.explanation,
        legitimate_interpretations=list(f.legitimate_interpretations_json or []),
        booking_id=f.booking_id,
        booking_variance_note=f.booking_variance_note,
        review_status=f.review_status,  # type: ignore[arg-type]
        reviewed_by_user_id=f.reviewed_by_user_id,
        reviewed_at=f.reviewed_at,
        admin_review_notes=f.admin_review_notes,
        created_at=f.created_at,
        updated_at=f.updated_at,
    )


def _build_units_lookup(
    db: Session, *, company_id: uuid.UUID
) -> dict[uuid.UUID, tuple[PropertyUnit, Project, ProjectWing, ProjectFloor]]:
    catalog = load_company_unit_catalog(db, company_id=company_id)
    return {e.unit.id: (e.unit, e.project, e.wing, e.floor) for e in catalog}


def _evaluate_dynamic_staleness(
    db: Session,
    *,
    res: PriceVerificationResult,
    latest_tx: TranscriptionResult | None,
    latest_analysis: ConversationAnalysisResult | None,
    latest_diar: SpeakerDiarizationResult | None,
    corrections: list[TranscriptCorrection],
) -> tuple[bool, str | None]:
    if res.is_stale:
        return True, res.stale_reason or "Upstream transcript, pricing ledger, or analysis changed."
    if latest_tx is not None and res.transcription_result_id != latest_tx.id:
        return True, "A newer transcript revision exists; re-run price verification."
    if latest_analysis is not None and res.analysis_result_id != latest_analysis.id:
        return True, "A newer Phase 6.3 contextual analysis exists; re-run price verification."
    if latest_diar is not None:
        if res.diarization_result_id != latest_diar.id:
            return True, "Speaker diarization changed after price verification."
        for spk in latest_diar.speakers:
            if spk.role_confirmed_at and spk.role_confirmed_at > res.created_at:
                return True, "Verified speaker roles changed after price verification."
    for corr in corrections:
        if corr.is_active and corr.created_at > res.created_at:
            return True, "Verified transcript correction added after price verification."

    unit_ids = {m.property_unit_id for m in res.property_matches if m.property_unit_id is not None}
    if unit_ids:
        newer_price = db.scalar(
            select(PropertyPriceHistory.id).where(
                PropertyPriceHistory.company_id == res.company_id,
                PropertyPriceHistory.property_unit_id.in_(unit_ids),
                PropertyPriceHistory.created_at > res.created_at,
            )
        )
        if newer_price is not None:
            return True, "Approved property pricing ledger updated after verification."

        newer_booking = db.scalar(
            select(Booking.id).where(
                Booking.company_id == res.company_id,
                Booking.property_unit_id.in_(unit_ids),
                Booking.updated_at > res.created_at,
            )
        )
        if newer_booking is not None:
            return True, "Booking price exception or status updated on matched property."
    return False, None


def _result_to_schema(
    res: PriceVerificationResult,
    *,
    units_by_id: dict[uuid.UUID, tuple[PropertyUnit, Project, ProjectWing, ProjectFloor]],
    is_stale: bool,
    stale_reason: str | None,
) -> PriceVerificationResultResponse:
    return PriceVerificationResultResponse(
        id=res.id,
        company_id=res.company_id,
        audio_recording_id=res.audio_recording_id,
        verification_job_id=res.verification_job_id,
        analysis_result_id=res.analysis_result_id,
        transcription_result_id=res.transcription_result_id,
        diarization_result_id=res.diarization_result_id,
        overall_outcome=res.overall_outcome,  # type: ignore[arg-type]
        matching_status=res.matching_status,  # type: ignore[arg-type]
        review_priority=res.review_priority,  # type: ignore[arg-type]
        comparison_date_used=res.comparison_date_used,
        comparison_date_source=res.comparison_date_source,
        property_inventory_count_snapshot=res.property_inventory_count_snapshot,
        limitations=list(res.limitations_json or []),
        summary=dict(res.summary_json or {}),
        is_stale=is_stale,
        stale_reason=stale_reason,
        created_at=res.created_at,
        updated_at=res.updated_at,
        property_matches=[
            _match_to_schema(m, units_by_id=units_by_id) for m in res.property_matches
        ],
        monetary_statements=[_statement_to_schema(s) for s in res.monetary_statements],
        findings=[_finding_to_schema(f, units_by_id=units_by_id) for f in res.findings],
    )


def mark_price_verifications_stale_for_recording(
    db: Session,
    *,
    recording_id: uuid.UUID,
    company_id: uuid.UUID,
    reason: str,
) -> None:
    """Flag existing price verification results stale when recording transcript/analysis/roles change."""
    rows = db.scalars(
        select(PriceVerificationResult).where(
            PriceVerificationResult.audio_recording_id == recording_id,
            PriceVerificationResult.company_id == company_id,
            PriceVerificationResult.is_stale.is_(False),
        )
    ).all()
    for row in rows:
        row.is_stale = True
        row.stale_reason = reason[:255]
    from app.modules.transcription.pipeline_service import (
        mark_pipelines_and_reports_stale_for_recording,
    )

    mark_pipelines_and_reports_stale_for_recording(
        db, recording_id=recording_id, company_id=company_id, reason=reason
    )


def mark_price_verifications_stale_for_unit(
    db: Session,
    *,
    unit_id: uuid.UUID,
    company_id: uuid.UUID,
    reason: str,
) -> None:
    """Flag existing price verification results stale when approved unit pricing or bookings change."""
    matched_res_ids = db.scalars(
        select(PriceVerificationPropertyMatch.verification_result_id)
        .where(
            PriceVerificationPropertyMatch.company_id == company_id,
            PriceVerificationPropertyMatch.property_unit_id == unit_id,
        )
        .distinct()
    ).all()
    if not matched_res_ids:
        return
    rows = db.scalars(
        select(PriceVerificationResult).where(
            PriceVerificationResult.id.in_(matched_res_ids),
            PriceVerificationResult.company_id == company_id,
            PriceVerificationResult.is_stale.is_(False),
        )
    ).all()
    for row in rows:
        row.is_stale = True
        row.stale_reason = reason[:255]
    from app.modules.transcription.pipeline_service import (
        mark_pipelines_and_reports_stale_for_unit,
    )

    mark_pipelines_and_reports_stale_for_unit(
        db, unit_id=unit_id, company_id=company_id, reason=reason
    )


def _assemble_normalized_statements(
    *,
    segments: list[AnalysisInputSegment],
    latest_analysis: ConversationAnalysisResult | None,
) -> list[NormalizedStatementInput]:
    """Assemble and deterministically normalize all monetary mentions from Qwen3 + transcript fallback."""
    seg_by_idx = {s.segment_index: s for s in segments}
    collected: list[NormalizedStatementInput] = []
    seen_keys: set[tuple[int, str]] = set()

    # 1. Start from Qwen3 contextual monetary mentions (when aligned to current transcript)
    if latest_analysis is not None:
        for raw_item in list(latest_analysis.mentioned_amounts_json or []):
            seg_idx = int(raw_item.get("segment_index", 0))
            seg = seg_by_idx.get(seg_idx)
            if seg is None:
                continue
            raw_amt = str(raw_item.get("raw_text") or "").strip()
            if not raw_amt:
                continue

            norm_val = normalize_indian_currency_text(raw_amt)
            cls = str(raw_item.get("classification") or "").strip().upper()
            if cls not in MONETARY_CLASSIFICATIONS:
                cls = _infer_classification_from_segment(seg, raw_amt)

            is_neg_hyp = bool(raw_item.get("is_negated_or_hypothetical", False))
            if seg.verified_speaker_role == "CUSTOMER" and cls == "SALESPERSON_QUOTED_PRICE":
                if _BUDGET_HINT_RE.search(seg.text):
                    cls = "CUSTOMER_BUDGET"
                elif _QUESTION_HINT_RE.search(seg.text):
                    cls = "HYPOTHETICAL_PRICE"

            seg_uid = str(
                seg.speaker_attributed_segment_id
                or seg.source_segment_id
                or f"idx:{seg.segment_index}"
            )
            unc_reason = (raw_item.get("uncertainty_note") or "").strip() or norm_val.uncertainty_reason
            is_unc = bool(norm_val.is_uncertain or raw_item.get("is_corrupted_or_uncertain"))

            key = (seg.segment_index, " ".join(raw_amt.lower().split()))
            if key not in seen_keys:
                seen_keys.add(key)
                collected.append(
                    NormalizedStatementInput(
                        raw_text=raw_amt,
                        classification=cls,
                        context_note=(raw_item.get("context") or seg.text)[:800],
                        recipient_or_purpose=raw_item.get("recipient_or_purpose"),
                        is_negated_or_hypothetical=is_neg_hyp,
                        is_corrupted_or_uncertain=is_unc,
                        uncertainty_reason=unc_reason,
                        currency=norm_val.currency,
                        normalized_amount_inr=norm_val.normalized_amount_inr,
                        range_min_inr=norm_val.range_min_inr,
                        range_max_inr=norm_val.range_max_inr,
                        parsed_unit_scale=norm_val.parsed_unit_scale,
                        segment_index=seg.segment_index,
                        evidence_segment_ids=list(raw_item.get("evidence_segment_ids") or [seg_uid]),
                        speaker_label=seg.speaker_label,
                        verified_speaker_role=seg.verified_speaker_role,
                        start_seconds=seg.start_seconds,
                        end_seconds=seg.end_seconds,
                        exact_quote=seg.text,
                    )
                )

    # 2. Deterministic multilingual regex pass to catch any Indian currency figure Qwen3 skipped
    for seg in segments:
        for m in _DETERMINISTIC_CURRENCY_RE.finditer(seg.text):
            raw_amt = m.group(0).strip()
            norm_key = (seg.segment_index, " ".join(raw_amt.lower().split()))
            if norm_key in seen_keys:
                continue
            norm_val = normalize_indian_currency_text(raw_amt)
            # Avoid duplicate capture if Qwen3 already captured the same normalized INR on this segment
            if norm_val.normalized_amount_inr is not None and any(
                c.segment_index == seg.segment_index
                and c.normalized_amount_inr == norm_val.normalized_amount_inr
                for c in collected
            ):
                continue

            cls = _infer_classification_from_segment(seg, raw_amt)
            is_neg_hyp = bool(_NEGATED_QUOTE_RE.search(seg.text))
            seg_uid = str(
                seg.speaker_attributed_segment_id
                or seg.source_segment_id
                or f"idx:{seg.segment_index}"
            )
            seen_keys.add(norm_key)
            collected.append(
                NormalizedStatementInput(
                    raw_text=raw_amt,
                    classification=cls,
                    context_note=seg.text[:800],
                    recipient_or_purpose=None,
                    is_negated_or_hypothetical=is_neg_hyp,
                    is_corrupted_or_uncertain=norm_val.is_uncertain,
                    uncertainty_reason=norm_val.uncertainty_reason,
                    currency=norm_val.currency,
                    normalized_amount_inr=norm_val.normalized_amount_inr,
                    range_min_inr=norm_val.range_min_inr,
                    range_max_inr=norm_val.range_max_inr,
                    parsed_unit_scale=norm_val.parsed_unit_scale,
                    segment_index=seg.segment_index,
                    evidence_segment_ids=[seg_uid],
                    speaker_label=seg.speaker_label,
                    verified_speaker_role=seg.verified_speaker_role,
                    start_seconds=seg.start_seconds,
                    end_seconds=seg.end_seconds,
                    exact_quote=seg.text,
                )
            )

    collected.sort(key=lambda s: (s.start_seconds, s.segment_index))
    return collected


def _infer_classification_from_segment(seg: AnalysisInputSegment, raw_amt: str) -> str:
    txt = seg.text
    if _PERSONAL_HINT_RE.search(txt):
        return "PERSONAL_PAYMENT_REQUEST"
    if seg.verified_speaker_role == "CUSTOMER":
        if _BUDGET_HINT_RE.search(txt):
            return "CUSTOMER_BUDGET"
        if _QUESTION_HINT_RE.search(txt):
            return "HYPOTHETICAL_PRICE"
    if _TOKEN_HINT_RE.search(txt):
        return "BOOKING_TOKEN"
    amt_pat = re.escape(raw_amt.strip())
    is_direct_discount_amt = bool(
        re.search(
            rf"(?:{amt_pat}\s*(?:ka|ki|ke|off|discount|concession|waiver|छूट|सवलत)|"
            rf"(?:discount|concession|waiver|छूट|सवलत)\s*(?:of|is|:|₹)?\s*{amt_pat})",
            txt,
            re.IGNORECASE,
        )
    )
    if is_direct_discount_amt:
        return "AUTHORIZED_DISCOUNT"
    if _CHARGE_HINT_RE.search(txt):
        # If the phrase explicitly says "52 lakh including 2 lakh parking", the larger figure is a quote, smaller is charge
        nv = normalize_indian_currency_text(raw_amt)
        if nv.normalized_amount_inr is not None and nv.normalized_amount_inr <= Decimal("1000000"):
            return "LEGITIMATE_ADDITIONAL_CHARGE"
    if _OFFICIAL_HINT_RE.search(txt):
        return "OFFICIAL_PROPERTY_PRICE"
    if _NEGATED_QUOTE_RE.search(txt):
        return "HYPOTHETICAL_PRICE"
    if _DISCOUNT_HINT_RE.search(txt) and not re.search(
        r"\b(?:after|post)\s+(?:management\s+|approved\s+|official\s+)?(?:discount|concession|waiver)\b",
        txt,
        re.IGNORECASE,
    ):
        nv = normalize_indian_currency_text(raw_amt)
        if nv.normalized_amount_inr is not None and nv.normalized_amount_inr <= Decimal("1000000"):
            return "AUTHORIZED_DISCOUNT"
    return "SALESPERSON_QUOTED_PRICE"


def _persist_verification_run(
    db: Session,
    *,
    job: PropertyPriceVerificationJob,
    rec: AudioRecording,
    latest_tx: TranscriptionResult,
    latest_diar: SpeakerDiarizationResult | None,
    latest_analysis: ConversationAnalysisResult | None,
    settings: Settings,
    admin_confirmed_unit_ids: list[uuid.UUID] | None = None,
    comparison_date_override: datetime | None = None,
    statement_overrides: dict[tuple[int, str], dict[str, Any]] | None = None,
) -> PriceVerificationResult:
    """Execute deterministic property matching, historical pricing & Decimal comparison and persist versioned snapshot."""
    segments = _assemble_analysis_input_segments(
        db, rec=rec, latest_tx=latest_tx, latest_diar=latest_diar
    )
    catalog = load_company_unit_catalog(db, company_id=rec.company_id)
    raw_statements = _assemble_normalized_statements(
        segments=segments, latest_analysis=latest_analysis
    )

    # Apply any prior/pending administrator statement verifications (without mutating transcript!)
    effective_statements: list[NormalizedStatementInput] = []
    override_meta_by_key: dict[tuple[int, str], dict[str, Any]] = dict(statement_overrides or {})
    for st in raw_statements:
        k = (st.segment_index, st.raw_text.lower().strip())
        ov = override_meta_by_key.get(k)
        if ov and not ov.get("is_excluded_from_comparison"):
            eff_amt = (
                ov["admin_verified_amount_inr"]
                if ov.get("admin_verified_amount_inr") is not None
                else st.normalized_amount_inr
            )
            eff_cls = ov.get("admin_verified_classification") or st.classification
            effective_statements.append(
                NormalizedStatementInput(
                    raw_text=st.raw_text,
                    classification=eff_cls,
                    context_note=st.context_note,
                    recipient_or_purpose=st.recipient_or_purpose,
                    is_negated_or_hypothetical=st.is_negated_or_hypothetical,
                    is_corrupted_or_uncertain=(eff_amt is None),
                    uncertainty_reason=None if eff_amt is not None else st.uncertainty_reason,
                    currency=st.currency,
                    normalized_amount_inr=eff_amt,
                    range_min_inr=st.range_min_inr,
                    range_max_inr=st.range_max_inr,
                    parsed_unit_scale=st.parsed_unit_scale,
                    segment_index=st.segment_index,
                    evidence_segment_ids=st.evidence_segment_ids,
                    speaker_label=st.speaker_label,
                    verified_speaker_role=st.verified_speaker_role,
                    start_seconds=st.start_seconds,
                    end_seconds=st.end_seconds,
                    exact_quote=st.exact_quote,
                )
            )
        elif ov and ov.get("is_excluded_from_comparison"):
            # Keep for audit trail, mark non-comparable so evaluator excludes it cleanly
            effective_statements.append(
                NormalizedStatementInput(
                    **{**st.__dict__, "is_negated_or_hypothetical": True}
                )
            )
        else:
            effective_statements.append(st)

    clues = extract_deterministic_property_clues(
        segments=segments,
        catalog=catalog,
        existing_specs=list(latest_analysis.discussed_properties_json or [])
        if latest_analysis
        else None,
    )
    matches = match_properties_for_recording(
        db,
        recording=rec,
        segments=segments,
        specs=clues,
        admin_confirmed_unit_ids=admin_confirmed_unit_ids,
    )

    linked_call: BusinessCall | None = None
    if rec.business_call_id is not None:
        linked_call = db.scalar(
            select(BusinessCall).where(
                BusinessCall.id == rec.business_call_id,
                BusinessCall.company_id == rec.company_id,
            )
        )

    snapshots_by_idx: dict[int, HistoricalPriceSnapshot] = {}
    for idx, pm in enumerate(matches):
        if pm.matched_unit is not None:
            snapshots_by_idx[idx] = resolve_historical_pricing(
                db,
                entry=pm.matched_unit,
                recording=rec,
                linked_call=linked_call,
                comparison_date_override=comparison_date_override,
            )

    evaluated = evaluate_price_comparisons(
        statements=effective_statements,
        property_matches=matches,
        snapshots_by_match_idx=snapshots_by_idx,
        segments=segments,
        variance_threshold_percent=Decimal(str(settings.price_variance_review_threshold_percent)),
    )

    # Compute overall summary metrics
    outcome_rank = {
        "POTENTIAL_OVERQUOTE": 9,
        "POTENTIAL_UNAUTHORIZED_DISCOUNT": 8,
        "UNVERIFIED_ADDITIONAL_CHARGE": 7,
        "NON_COMPARABLE_AMOUNTS": 6,
        "NEEDS_ADMIN_VERIFICATION": 5,
        "HISTORICAL_PRICE_UNAVAILABLE": 4,
        "AMBIGUOUS_PROPERTY": 3,
        "INSUFFICIENT_PRICE_EVIDENCE": 2,
        "PRICE_MATCHED": 1,
    }
    primary_eval = max(evaluated, key=lambda e: outcome_rank.get(e.outcome, 0))
    overall_outcome = primary_eval.outcome
    primary_match = matches[0]
    overall_prio = (
        "HIGH"
        if any(e.review_priority == "HIGH" for e in evaluated)
        else "MEDIUM"
        if any(e.review_priority == "MEDIUM" for e in evaluated)
        else "LOW"
    )
    first_snap = snapshots_by_idx.get(0)
    limitations: list[str] = []
    if not matches[0].inventory_available:
        limitations.append(
            "No property inventory is available for price verification. Add property units and approved prices first."
        )
    if first_snap and first_snap.limitation_note:
        limitations.append(first_snap.limitation_note)
    limitations.append(
        "Database verification compares transcript statements against PostgreSQL approved property ledgers and does not automatically confirm intent or modify bookings."
    )

    # Remove any prior result tied to this specific job_id
    existing_for_job = db.scalar(
        select(PriceVerificationResult).where(
            PriceVerificationResult.verification_job_id == job.id
        )
    )
    if existing_for_job is not None:
        db.delete(existing_for_job)
        db.flush()

    res = PriceVerificationResult(
        company_id=rec.company_id,
        audio_recording_id=rec.id,
        verification_job_id=job.id,
        analysis_result_id=latest_analysis.id if latest_analysis else None,
        transcription_result_id=latest_tx.id,
        diarization_result_id=latest_diar.id if latest_diar else None,
        overall_outcome=overall_outcome,
        matching_status=primary_match.match_status,
        review_priority=overall_prio,
        comparison_date_used=first_snap.comparison_date_used if first_snap else (comparison_date_override or rec.recorded_at),
        comparison_date_source=first_snap.comparison_date_source if first_snap else "MISSING",
        property_inventory_count_snapshot=len(catalog),
        limitations_json=limitations,
        summary_json={
            "matched_units_count": sum(1 for m in matches if m.matched_unit is not None),
            "total_statements_extracted": len(effective_statements),
            "comparable_quotes_count": sum(
                1
                for s in effective_statements
                if s.classification in COMPARABLE_QUOTE_CLASSES
                and not s.is_negated_or_hypothetical
            ),
            "discrepancy_count": sum(
                1
                for e in evaluated
                if e.outcome
                in (
                    "POTENTIAL_OVERQUOTE",
                    "POTENTIAL_UNAUTHORIZED_DISCOUNT",
                    "UNVERIFIED_ADDITIONAL_CHARGE",
                )
            ),
        },
        is_stale=False,
    )
    db.add(res)
    db.flush()

    match_rows: list[PriceVerificationPropertyMatch] = []
    for pm in matches:
        mrow = PriceVerificationPropertyMatch(
            company_id=rec.company_id,
            verification_result_id=res.id,
            audio_recording_id=rec.id,
            project_id=pm.matched_unit.project.id if pm.matched_unit else None,
            property_unit_id=pm.matched_unit.unit.id if pm.matched_unit else None,
            match_status=pm.match_status,
            match_method=pm.match_method,
            is_admin_confirmed=pm.is_admin_confirmed,
            admin_confirmed_by_user_id=job.requested_by_user_id if pm.is_admin_confirmed else None,
            admin_confirmed_at=utc_now() if pm.is_admin_confirmed else None,
            discussed_project_name=pm.descriptor.project_name,
            discussed_project_code=pm.descriptor.project_code,
            discussed_wing_or_tower=pm.descriptor.wing_or_tower,
            discussed_floor_number=pm.descriptor.floor_number,
            discussed_unit_number=pm.descriptor.flat_or_unit_number,
            discussed_configuration=pm.descriptor.property_configuration,
            discussed_carpet_area=pm.descriptor.carpet_area_sqft,
            candidate_units_json=pm.candidate_units,
            matching_evidence_json=pm.matching_evidence,
        )
        db.add(mrow)
        match_rows.append(mrow)
    db.flush()

    stmt_rows_by_key: dict[tuple[int, str], ExtractedMonetaryStatement] = {}
    for st in raw_statements:
        k = (st.segment_index, st.raw_text.lower().strip())
        ov = override_meta_by_key.get(k)
        srow = ExtractedMonetaryStatement(
            company_id=rec.company_id,
            verification_result_id=res.id,
            audio_recording_id=rec.id,
            property_match_id=match_rows[0].id if match_rows else None,
            speaker_label=st.speaker_label,
            verified_speaker_role=st.verified_speaker_role,
            evidence_segment_ids_json=st.evidence_segment_ids,
            evidence_segment_indices_json=[st.segment_index],
            start_seconds=st.start_seconds,
            end_seconds=st.end_seconds,
            exact_quote=st.exact_quote,
            raw_amount_text=st.raw_text,
            currency=st.currency,
            normalized_amount_inr=st.normalized_amount_inr,
            range_min_inr=st.range_min_inr,
            range_max_inr=st.range_max_inr,
            parsed_unit_scale=st.parsed_unit_scale,
            classification=st.classification,
            recipient_or_purpose=st.recipient_or_purpose,
            context_note=st.context_note,
            is_negated_or_hypothetical=st.is_negated_or_hypothetical,
            is_corrupted_or_uncertain=st.is_corrupted_or_uncertain,
            uncertainty_reason=st.uncertainty_reason,
            admin_verified_amount_inr=ov.get("admin_verified_amount_inr") if ov else None,
            admin_verified_classification=ov.get("admin_verified_classification") if ov else None,
            is_excluded_from_comparison=bool(ov.get("is_excluded_from_comparison")) if ov else False,
            corrected_by_user_id=ov.get("corrected_by_user_id") if ov else None,
            corrected_at=ov.get("corrected_at") if ov else None,
            correction_notes=ov.get("correction_notes") if ov else None,
        )
        db.add(srow)
        stmt_rows_by_key[k] = srow
    db.flush()

    analysis_findings = list(latest_analysis.findings) if latest_analysis else []
    for ev in evaluated:
        matched_pm_row = next(
            (m for m, pm in zip(match_rows, matches) if pm is ev.property_match),
            match_rows[0] if match_rows else None,
        )
        matched_stmt_row = (
            stmt_rows_by_key.get((ev.statement.segment_index, ev.statement.raw_text.lower().strip()))
            if ev.statement
            else None
        )
        linked_af_id: uuid.UUID | None = None
        if ev.statement and analysis_findings:
            for af in analysis_findings:
                if ev.statement.segment_index in (af.evidence_segment_indices_json or []):
                    linked_af_id = af.id
                    break
        elif analysis_findings:
            linked_af_id = analysis_findings[0].id

        db.add(
            PriceVerificationFinding(
                company_id=rec.company_id,
                verification_result_id=res.id,
                audio_recording_id=rec.id,
                property_match_id=matched_pm_row.id if matched_pm_row else None,
                monetary_statement_id=matched_stmt_row.id if matched_stmt_row else None,
                linked_analysis_finding_id=linked_af_id,
                property_unit_id=ev.property_match.matched_unit.unit.id
                if ev.property_match.matched_unit
                else None,
                pricing_history_id=ev.price_snapshot.pricing_history_id
                if ev.price_snapshot
                else None,
                pricing_version_used=ev.price_snapshot.pricing_version
                if ev.price_snapshot
                else None,
                pricing_effective_at=ev.price_snapshot.effective_at
                if ev.price_snapshot
                else None,
                approved_base_price=ev.approved_amount,
                verified_additional_charges=ev.verified_charges,
                verified_applicable_taxes=ev.verified_taxes,
                verified_authorized_discount=ev.verified_discounts,
                expected_deal_value=ev.expected_deal_value,
                quoted_amount=ev.quoted_amount,
                unexplained_difference=ev.unexplained_difference,
                variance_percentage=ev.variance_percentage,
                currency="INR",
                outcome=ev.outcome,
                review_priority=ev.review_priority,
                evidence_segment_ids_json=ev.statement.evidence_segment_ids
                if ev.statement
                else [],
                evidence_segment_indices_json=[ev.statement.segment_index]
                if ev.statement
                else [],
                exact_quote=ev.statement.exact_quote if ev.statement else None,
                speaker_label=ev.statement.speaker_label if ev.statement else None,
                verified_speaker_role=ev.statement.verified_speaker_role
                if ev.statement
                else None,
                start_seconds=ev.statement.start_seconds if ev.statement else None,
                end_seconds=ev.statement.end_seconds if ev.statement else None,
                explanation=ev.explanation,
                legitimate_interpretations_json=ev.legitimate_interpretations,
                booking_id=ev.price_snapshot.booking_id if ev.price_snapshot else None,
                booking_variance_note=ev.booking_variance_note,
                review_status="PENDING_REVIEW",
            )
        )

    db.flush()
    return res


def start_price_verification_for_admin(
    db: Session,
    *,
    admin_user: User,
    recording_id: uuid.UUID,
    payload: PriceVerificationStartRequest,
    settings: Settings,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> PropertyPriceVerificationJobResponse:
    if not settings.price_verification_enabled:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Property price verification is disabled in server configuration.",
        )

    rec = db.scalar(
        select(AudioRecording).where(
            AudioRecording.id == recording_id,
            AudioRecording.company_id == admin_user.company_id,
        )
    )
    if rec is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Audio recording not found."
        )
    if rec.status != "AVAILABLE":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Audio recording is deleted or unavailable.",
        )

    latest_tx = db.scalar(
        select(TranscriptionResult)
        .options(selectinload(TranscriptionResult.segments))
        .where(
            TranscriptionResult.audio_recording_id == rec.id,
            TranscriptionResult.company_id == admin_user.company_id,
        )
        .order_by(TranscriptionResult.created_at.desc())
        .limit(1)
    )
    if latest_tx is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Complete local transcription before starting property price verification.",
        )

    latest_analysis = db.scalar(
        select(ConversationAnalysisResult)
        .options(selectinload(ConversationAnalysisResult.findings))
        .where(
            ConversationAnalysisResult.audio_recording_id == rec.id,
            ConversationAnalysisResult.company_id == admin_user.company_id,
        )
        .order_by(ConversationAnalysisResult.created_at.desc())
        .limit(1)
    )
    latest_diar = db.scalar(
        select(SpeakerDiarizationResult)
        .options(
            selectinload(SpeakerDiarizationResult.speakers),
            selectinload(SpeakerDiarizationResult.attributed_segments),
        )
        .where(
            SpeakerDiarizationResult.audio_recording_id == rec.id,
            SpeakerDiarizationResult.company_id == admin_user.company_id,
        )
        .order_by(SpeakerDiarizationResult.created_at.desc())
        .limit(1)
    )

    active = db.scalar(
        select(PropertyPriceVerificationJob).where(
            PropertyPriceVerificationJob.audio_recording_id == rec.id,
            PropertyPriceVerificationJob.status.in_(("QUEUED", "PROCESSING")),
        )
    )
    if active is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Property price verification is already {active.status.lower()} for this recording.",
        )

    # Carry forward admin-confirmed property unit(s) cleanly if re-verifying same recording
    prev_res = db.scalar(
        select(PriceVerificationResult)
        .options(
            selectinload(PriceVerificationResult.property_matches),
            selectinload(PriceVerificationResult.monetary_statements),
        )
        .where(
            PriceVerificationResult.audio_recording_id == rec.id,
            PriceVerificationResult.company_id == admin_user.company_id,
        )
        .order_by(PriceVerificationResult.created_at.desc())
        .limit(1)
    )
    confirmed_ids = (
        [
            m.property_unit_id
            for m in prev_res.property_matches
            if m.is_admin_confirmed and m.property_unit_id is not None
        ]
        if prev_res and prev_res.transcription_result_id == latest_tx.id
        else None
    )
    stmt_overrides = (
        {
            (s.evidence_segment_indices_json[0], s.raw_amount_text.lower().strip()): {
                "admin_verified_amount_inr": s.admin_verified_amount_inr,
                "admin_verified_classification": s.admin_verified_classification,
                "is_excluded_from_comparison": s.is_excluded_from_comparison,
                "corrected_by_user_id": s.corrected_by_user_id,
                "corrected_at": s.corrected_at,
                "correction_notes": s.correction_notes,
            }
            for s in prev_res.monetary_statements
            if s.evidence_segment_indices_json
            and (
                s.admin_verified_amount_inr is not None
                or s.admin_verified_classification is not None
                or s.is_excluded_from_comparison
            )
        }
        if prev_res and prev_res.transcription_result_id == latest_tx.id
        else None
    )

    can_run_deterministic_now = bool(payload.use_cached_analysis)

    if can_run_deterministic_now:
        started_wall = time.perf_counter()
        job = PropertyPriceVerificationJob(
            company_id=admin_user.company_id,
            audio_recording_id=rec.id,
            conversation_analysis_result_id=latest_analysis.id if latest_analysis else None,
            transcription_result_id=latest_tx.id,
            requested_by_user_id=admin_user.id,
            status="PROCESSING",
            attempt_number=1,
            max_attempts=3,
            worker_id="api-deterministic-sync",
            queued_at=utc_now(),
            started_at=utc_now(),
            heartbeat_at=utc_now(),
        )
        db.add(job)
        try:
            db.flush()
            res = _persist_verification_run(
                db,
                job=job,
                rec=rec,
                latest_tx=latest_tx,
                latest_diar=latest_diar,
                latest_analysis=latest_analysis,
                settings=settings,
                admin_confirmed_unit_ids=confirmed_ids or None,
                comparison_date_override=payload.comparison_date_override,
                statement_overrides=stmt_overrides,
            )
        except IntegrityError as exc:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Another property price verification job is already active for this recording.",
            ) from exc

        job.status = "COMPLETED"
        job.completed_at = utc_now()
        job.heartbeat_at = job.completed_at
        job.processing_duration_seconds = round(time.perf_counter() - started_wall, 3)
        record_audit_log(
            db,
            action="AI_PRICE_VERIFICATION_COMPLETED",
            resource_type="PRICE_VERIFICATION_JOB",
            company_id=admin_user.company_id,
            actor_user_id=admin_user.id,
            actor_role="ADMIN",
            resource_id=str(job.id),
            ip_address=ip_address,
            user_agent=user_agent,
            details={
                "recording_id": str(rec.id),
                "overall_outcome": res.overall_outcome,
                "matching_status": res.matching_status,
                "used_cached_analysis": latest_analysis is not None,
            },
        )
        db.commit()
        db.refresh(job)
        return _job_to_schema(job)

    # Otherwise enqueue background job so analysis_worker executes fresh Qwen3 extraction + Phase 6.4 comparison
    job = PropertyPriceVerificationJob(
        company_id=admin_user.company_id,
        audio_recording_id=rec.id,
        conversation_analysis_result_id=latest_analysis.id if latest_analysis else None,
        transcription_result_id=latest_tx.id,
        requested_by_user_id=admin_user.id,
        status="QUEUED",
        attempt_number=1,
        max_attempts=3,
        queued_at=utc_now(),
    )
    db.add(job)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Another property price verification job is already active.",
        ) from exc

    record_audit_log(
        db,
        action="AI_PRICE_VERIFICATION_QUEUED",
        resource_type="PRICE_VERIFICATION_JOB",
        company_id=admin_user.company_id,
        actor_user_id=admin_user.id,
        actor_role="ADMIN",
        resource_id=str(job.id),
        ip_address=ip_address,
        user_agent=user_agent,
        details={"recording_id": str(rec.id)},
    )
    db.commit()
    db.refresh(job)
    return _job_to_schema(job)


def get_price_verification_workspace_for_admin(
    db: Session,
    *,
    admin_user: User,
    recording_id: uuid.UUID,
    settings: Settings,
) -> RecordingPriceVerificationWorkspaceResponse:
    rec = db.scalar(
        select(AudioRecording).where(
            AudioRecording.id == recording_id,
            AudioRecording.company_id == admin_user.company_id,
        )
    )
    if rec is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Audio recording not found."
        )

    latest_job = db.scalar(
        select(PropertyPriceVerificationJob)
        .where(
            PropertyPriceVerificationJob.audio_recording_id == recording_id,
            PropertyPriceVerificationJob.company_id == admin_user.company_id,
        )
        .order_by(PropertyPriceVerificationJob.created_at.desc())
        .limit(1)
    )
    latest_res = db.scalar(
        select(PriceVerificationResult)
        .options(
            selectinload(PriceVerificationResult.property_matches),
            selectinload(PriceVerificationResult.monetary_statements),
            selectinload(PriceVerificationResult.findings),
        )
        .where(
            PriceVerificationResult.audio_recording_id == recording_id,
            PriceVerificationResult.company_id == admin_user.company_id,
        )
        .order_by(PriceVerificationResult.created_at.desc())
        .limit(1)
    )
    latest_tx = db.scalar(
        select(TranscriptionResult)
        .where(
            TranscriptionResult.audio_recording_id == recording_id,
            TranscriptionResult.company_id == admin_user.company_id,
        )
        .order_by(TranscriptionResult.created_at.desc())
        .limit(1)
    )
    latest_analysis = db.scalar(
        select(ConversationAnalysisResult)
        .options(selectinload(ConversationAnalysisResult.findings))
        .where(
            ConversationAnalysisResult.audio_recording_id == recording_id,
            ConversationAnalysisResult.company_id == admin_user.company_id,
        )
        .order_by(ConversationAnalysisResult.created_at.desc())
        .limit(1)
    )
    latest_diar = db.scalar(
        select(SpeakerDiarizationResult)
        .options(selectinload(SpeakerDiarizationResult.speakers))
        .where(
            SpeakerDiarizationResult.audio_recording_id == recording_id,
            SpeakerDiarizationResult.company_id == admin_user.company_id,
        )
        .order_by(SpeakerDiarizationResult.created_at.desc())
        .limit(1)
    )
    corrections = list(
        db.scalars(
            select(TranscriptCorrection).where(
                TranscriptCorrection.audio_recording_id == recording_id,
                TranscriptCorrection.company_id == admin_user.company_id,
            )
        ).all()
    )

    catalog = load_company_unit_catalog(db, company_id=admin_user.company_id)
    units_by_id = {e.unit.id: (e.unit, e.project, e.wing, e.floor) for e in catalog}
    units_preview = [
        {
            "property_unit_id": str(e.unit.id),
            "project_name": e.project.name,
            "wing_code": e.wing.code,
            "floor_number": e.floor.floor_number,
            "unit_number": e.unit.unit_number,
            "property_type": e.unit.property_type,
            "approved_base_price": str(e.unit.approved_base_price),
            "approved_total_price": str(e.unit.approved_total_price),
            "pricing_version": e.unit.pricing_version,
        }
        for e in catalog[:50]
    ]

    is_stale = False
    stale_reason = None
    res_schema = None
    if latest_res is not None:
        is_stale, stale_reason = _evaluate_dynamic_staleness(
            db,
            res=latest_res,
            latest_tx=latest_tx,
            latest_analysis=latest_analysis,
            latest_diar=latest_diar,
            corrections=corrections,
        )
        res_schema = _result_to_schema(
            latest_res,
            units_by_id=units_by_id,
            is_stale=is_stale,
            stale_reason=stale_reason,
        )

    linked_afs = (
        [_analysis_finding_to_schema(f) for f in latest_analysis.findings]
        if latest_analysis
        else []
    )
    computed_status = latest_job.status if latest_job else "NOT_STARTED"

    return RecordingPriceVerificationWorkspaceResponse(
        audio_recording_id=recording_id,
        price_verification_enabled=settings.price_verification_enabled,
        status=computed_status,  # type: ignore[arg-type]
        is_stale=is_stale,
        stale_reason=stale_reason,
        inventory_unit_count=len(catalog),
        company_units_preview=units_preview,
        latest_job=_job_to_schema(latest_job) if latest_job else None,
        latest_result=res_schema,
        linked_analysis_findings=linked_afs,
    )


def confirm_property_match_for_admin(
    db: Session,
    *,
    admin_user: User,
    recording_id: uuid.UUID,
    payload: PropertyMatchConfirmRequest,
    settings: Settings,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> PriceVerificationResultResponse:
    rec = db.scalar(
        select(AudioRecording).where(
            AudioRecording.id == recording_id,
            AudioRecording.company_id == admin_user.company_id,
        )
    )
    if rec is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Audio recording not found."
        )

    target_unit = db.scalar(
        select(PropertyUnit).where(
            PropertyUnit.id == payload.property_unit_id,
            PropertyUnit.company_id == admin_user.company_id,
        )
    )
    if target_unit is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Selected property unit not found in your company.",
        )

    latest_tx = db.scalar(
        select(TranscriptionResult)
        .options(selectinload(TranscriptionResult.segments))
        .where(
            TranscriptionResult.audio_recording_id == rec.id,
            TranscriptionResult.company_id == admin_user.company_id,
        )
        .order_by(TranscriptionResult.created_at.desc())
        .limit(1)
    )
    if latest_tx is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="No completed transcript exists yet for this recording.",
        )
    latest_analysis = db.scalar(
        select(ConversationAnalysisResult)
        .options(selectinload(ConversationAnalysisResult.findings))
        .where(
            ConversationAnalysisResult.audio_recording_id == rec.id,
            ConversationAnalysisResult.company_id == admin_user.company_id,
        )
        .order_by(ConversationAnalysisResult.created_at.desc())
        .limit(1)
    )
    latest_diar = db.scalar(
        select(SpeakerDiarizationResult)
        .options(
            selectinload(SpeakerDiarizationResult.speakers),
            selectinload(SpeakerDiarizationResult.attributed_segments),
        )
        .where(
            SpeakerDiarizationResult.audio_recording_id == rec.id,
            SpeakerDiarizationResult.company_id == admin_user.company_id,
        )
        .order_by(SpeakerDiarizationResult.created_at.desc())
        .limit(1)
    )

    prev_res = db.scalar(
        select(PriceVerificationResult)
        .options(selectinload(PriceVerificationResult.monetary_statements))
        .where(
            PriceVerificationResult.audio_recording_id == rec.id,
            PriceVerificationResult.company_id == admin_user.company_id,
        )
        .order_by(PriceVerificationResult.created_at.desc())
        .limit(1)
    )
    stmt_overrides = (
        {
            (s.evidence_segment_indices_json[0], s.raw_amount_text.lower().strip()): {
                "admin_verified_amount_inr": s.admin_verified_amount_inr,
                "admin_verified_classification": s.admin_verified_classification,
                "is_excluded_from_comparison": s.is_excluded_from_comparison,
                "corrected_by_user_id": s.corrected_by_user_id,
                "corrected_at": s.corrected_at,
                "correction_notes": s.correction_notes,
            }
            for s in prev_res.monetary_statements
            if s.evidence_segment_indices_json
            and (
                s.admin_verified_amount_inr is not None
                or s.admin_verified_classification is not None
                or s.is_excluded_from_comparison
            )
        }
        if prev_res
        else None
    )

    job = PropertyPriceVerificationJob(
        company_id=admin_user.company_id,
        audio_recording_id=rec.id,
        conversation_analysis_result_id=latest_analysis.id if latest_analysis else None,
        transcription_result_id=latest_tx.id,
        requested_by_user_id=admin_user.id,
        status="COMPLETED",
        attempt_number=1,
        max_attempts=3,
        worker_id="api-admin-confirm",
        queued_at=utc_now(),
        started_at=utc_now(),
        heartbeat_at=utc_now(),
        completed_at=utc_now(),
        processing_duration_seconds=0.01,
    )
    db.add(job)
    db.flush()

    res = _persist_verification_run(
        db,
        job=job,
        rec=rec,
        latest_tx=latest_tx,
        latest_diar=latest_diar,
        latest_analysis=latest_analysis,
        settings=settings,
        admin_confirmed_unit_ids=[target_unit.id],
        comparison_date_override=payload.comparison_date_override,
        statement_overrides=stmt_overrides,
    )
    record_audit_log(
        db,
        action="AI_PRICE_MATCH_CONFIRMED",
        resource_type="PRICE_VERIFICATION_RESULT",
        company_id=admin_user.company_id,
        actor_user_id=admin_user.id,
        actor_role="ADMIN",
        resource_id=str(res.id),
        ip_address=ip_address,
        user_agent=user_agent,
        details={
            "recording_id": str(rec.id),
            "property_unit_id": str(target_unit.id),
            "overall_outcome": res.overall_outcome,
        },
    )
    from app.modules.transcription.pipeline_service import (
        resume_waiting_pipelines_after_admin_property_confirm,
    )

    resume_waiting_pipelines_after_admin_property_confirm(
        db,
        recording_id=rec.id,
        company_id=admin_user.company_id,
        settings=settings,
    )
    db.commit()

    refreshed = db.scalar(
        select(PriceVerificationResult)
        .options(
            selectinload(PriceVerificationResult.property_matches),
            selectinload(PriceVerificationResult.monetary_statements),
            selectinload(PriceVerificationResult.findings),
        )
        .where(PriceVerificationResult.id == res.id)
    )
    assert refreshed is not None
    return _result_to_schema(
        refreshed,
        units_by_id=_build_units_lookup(db, company_id=admin_user.company_id),
        is_stale=False,
        stale_reason=None,
    )


def correct_monetary_statement_for_admin(
    db: Session,
    *,
    admin_user: User,
    recording_id: uuid.UUID,
    statement_id: uuid.UUID,
    payload: MonetaryStatementCorrectionRequest,
    settings: Settings,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> PriceVerificationResultResponse:
    st_row = db.scalar(
        select(ExtractedMonetaryStatement).where(
            ExtractedMonetaryStatement.id == statement_id,
            ExtractedMonetaryStatement.audio_recording_id == recording_id,
            ExtractedMonetaryStatement.company_id == admin_user.company_id,
        )
    )
    if st_row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Extracted monetary statement not found for this recording.",
        )

    if (
        payload.admin_verified_classification is not None
        and payload.admin_verified_classification.strip().upper() not in MONETARY_CLASSIFICATIONS
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported monetary classification value.",
        )

    ver_res = db.scalar(
        select(PriceVerificationResult)
        .options(
            selectinload(PriceVerificationResult.property_matches),
            selectinload(PriceVerificationResult.monetary_statements),
        )
        .where(PriceVerificationResult.id == st_row.verification_result_id)
    )
    rec = db.scalar(
        select(AudioRecording).where(
            AudioRecording.id == recording_id,
            AudioRecording.company_id == admin_user.company_id,
        )
    )
    assert ver_res is not None and rec is not None

    latest_tx = db.scalar(
        select(TranscriptionResult)
        .options(selectinload(TranscriptionResult.segments))
        .where(
            TranscriptionResult.audio_recording_id == rec.id,
            TranscriptionResult.company_id == admin_user.company_id,
        )
        .order_by(TranscriptionResult.created_at.desc())
        .limit(1)
    )
    latest_analysis = db.scalar(
        select(ConversationAnalysisResult)
        .options(selectinload(ConversationAnalysisResult.findings))
        .where(
            ConversationAnalysisResult.audio_recording_id == rec.id,
            ConversationAnalysisResult.company_id == admin_user.company_id,
        )
        .order_by(ConversationAnalysisResult.created_at.desc())
        .limit(1)
    )
    latest_diar = db.scalar(
        select(SpeakerDiarizationResult)
        .options(
            selectinload(SpeakerDiarizationResult.speakers),
            selectinload(SpeakerDiarizationResult.attributed_segments),
        )
        .where(
            SpeakerDiarizationResult.audio_recording_id == rec.id,
            SpeakerDiarizationResult.company_id == admin_user.company_id,
        )
        .order_by(SpeakerDiarizationResult.created_at.desc())
        .limit(1)
    )
    assert latest_tx is not None

    now = utc_now()
    overrides: dict[tuple[int, str], dict[str, Any]] = {}
    for s in ver_res.monetary_statements:
        if not s.evidence_segment_indices_json:
            continue
        k = (s.evidence_segment_indices_json[0], s.raw_amount_text.lower().strip())
        if s.id == st_row.id:
            overrides[k] = {
                "admin_verified_amount_inr": payload.admin_verified_amount_inr,
                "admin_verified_classification": (
                    payload.admin_verified_classification.strip().upper()
                    if payload.admin_verified_classification
                    else None
                ),
                "is_excluded_from_comparison": payload.is_excluded_from_comparison,
                "corrected_by_user_id": admin_user.id,
                "corrected_at": now,
                "correction_notes": (payload.correction_notes or "").strip() or None,
            }
        elif (
            s.admin_verified_amount_inr is not None
            or s.admin_verified_classification is not None
            or s.is_excluded_from_comparison
        ):
            overrides[k] = {
                "admin_verified_amount_inr": s.admin_verified_amount_inr,
                "admin_verified_classification": s.admin_verified_classification,
                "is_excluded_from_comparison": s.is_excluded_from_comparison,
                "corrected_by_user_id": s.corrected_by_user_id,
                "corrected_at": s.corrected_at,
                "correction_notes": s.correction_notes,
            }

    confirmed_ids = [
        m.property_unit_id
        for m in ver_res.property_matches
        if m.is_admin_confirmed and m.property_unit_id is not None
    ]

    job = PropertyPriceVerificationJob(
        company_id=admin_user.company_id,
        audio_recording_id=rec.id,
        conversation_analysis_result_id=latest_analysis.id if latest_analysis else None,
        transcription_result_id=latest_tx.id,
        requested_by_user_id=admin_user.id,
        status="COMPLETED",
        attempt_number=1,
        max_attempts=3,
        worker_id="api-statement-verify",
        queued_at=now,
        started_at=now,
        heartbeat_at=now,
        completed_at=now,
        processing_duration_seconds=0.01,
    )
    db.add(job)
    db.flush()

    new_res = _persist_verification_run(
        db,
        job=job,
        rec=rec,
        latest_tx=latest_tx,
        latest_diar=latest_diar,
        latest_analysis=latest_analysis,
        settings=settings,
        admin_confirmed_unit_ids=confirmed_ids or None,
        comparison_date_override=ver_res.comparison_date_used
        if ver_res.comparison_date_source == "ADMIN_OVERRIDE"
        else None,
        statement_overrides=overrides,
    )

    record_audit_log(
        db,
        action="AI_MONETARY_STATEMENT_VERIFIED",
        resource_type="EXTRACTED_MONETARY_STATEMENT",
        company_id=admin_user.company_id,
        actor_user_id=admin_user.id,
        actor_role="ADMIN",
        resource_id=str(st_row.id),
        ip_address=ip_address,
        user_agent=user_agent,
        details={
            "recording_id": str(recording_id),
            "raw_amount_text": st_row.raw_amount_text,
            "admin_verified_amount_inr": str(payload.admin_verified_amount_inr)
            if payload.admin_verified_amount_inr is not None
            else None,
            "is_excluded": payload.is_excluded_from_comparison,
            "new_overall_outcome": new_res.overall_outcome,
        },
    )
    db.commit()

    refreshed = db.scalar(
        select(PriceVerificationResult)
        .options(
            selectinload(PriceVerificationResult.property_matches),
            selectinload(PriceVerificationResult.monetary_statements),
            selectinload(PriceVerificationResult.findings),
        )
        .where(PriceVerificationResult.id == new_res.id)
    )
    assert refreshed is not None
    return _result_to_schema(
        refreshed,
        units_by_id=_build_units_lookup(db, company_id=admin_user.company_id),
        is_stale=False,
        stale_reason=None,
    )


def review_price_finding_for_admin(
    db: Session,
    *,
    admin_user: User,
    recording_id: uuid.UUID,
    finding_id: uuid.UUID,
    payload: PriceFindingReviewUpdateRequest,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> PriceVerificationFindingResponse:
    finding = db.scalar(
        select(PriceVerificationFinding).where(
            PriceVerificationFinding.id == finding_id,
            PriceVerificationFinding.audio_recording_id == recording_id,
            PriceVerificationFinding.company_id == admin_user.company_id,
        )
    )
    if finding is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Price verification finding not found for this recording.",
        )

    finding.review_status = payload.review_status
    finding.admin_review_notes = (payload.admin_review_notes or "").strip() or None
    finding.reviewed_by_user_id = admin_user.id
    finding.reviewed_at = utc_now()

    record_audit_log(
        db,
        action="AI_PRICE_FINDING_REVIEWED",
        resource_type="PRICE_VERIFICATION_FINDING",
        company_id=admin_user.company_id,
        actor_user_id=admin_user.id,
        actor_role="ADMIN",
        resource_id=str(finding.id),
        ip_address=ip_address,
        user_agent=user_agent,
        details={
            "recording_id": str(recording_id),
            "outcome": finding.outcome,
            "review_status": finding.review_status,
            "has_notes": bool(finding.admin_review_notes),
        },
    )
    db.commit()
    db.refresh(finding)
    return _finding_to_schema(
        finding, units_by_id=_build_units_lookup(db, company_id=admin_user.company_id)
    )


def get_price_verification_job_for_admin(
    db: Session, *, admin_user: User, job_id: uuid.UUID
) -> PropertyPriceVerificationJobResponse:
    job = db.scalar(
        select(PropertyPriceVerificationJob).where(
            PropertyPriceVerificationJob.id == job_id,
            PropertyPriceVerificationJob.company_id == admin_user.company_id,
        )
    )
    if job is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Property price verification job not found.",
        )
    return _job_to_schema(job)


def retry_price_verification_job_for_admin(
    db: Session,
    *,
    admin_user: User,
    job_id: uuid.UUID,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> PropertyPriceVerificationJobResponse:
    job = db.scalar(
        select(PropertyPriceVerificationJob).where(
            PropertyPriceVerificationJob.id == job_id,
            PropertyPriceVerificationJob.company_id == admin_user.company_id,
        )
    )
    if job is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Property price verification job not found.",
        )
    if job.status in ("QUEUED", "PROCESSING"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Verification job is currently {job.status.lower()} and cannot be retried.",
        )
    if job.status == "COMPLETED":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Completed job already succeeded; run a fresh price verification instead.",
        )

    job.status = "QUEUED"
    job.attempt_number = job.attempt_number + 1
    job.max_attempts = max(job.max_attempts, job.attempt_number)
    job.worker_id = None
    job.error_message = None
    job.started_at = None
    job.heartbeat_at = None
    job.completed_at = None
    job.processing_duration_seconds = None
    job.queued_at = utc_now()

    record_audit_log(
        db,
        action="AI_PRICE_VERIFICATION_RETRIED",
        resource_type="PRICE_VERIFICATION_JOB",
        company_id=admin_user.company_id,
        actor_user_id=admin_user.id,
        actor_role="ADMIN",
        resource_id=str(job.id),
        ip_address=ip_address,
        user_agent=user_agent,
        details={"attempt_number": job.attempt_number},
    )
    db.commit()
    db.refresh(job)
    return _job_to_schema(job)


# ---------------------------------------------------------------------------
# Durable Worker Methods (for queued fresh Qwen3 + Phase 6.4 runs)
# ---------------------------------------------------------------------------


def recover_stale_price_verification_jobs(db: Session, *, settings: Settings) -> int:
    cutoff = utc_now() - timedelta(
        seconds=max(30, settings.analysis_stale_job_timeout_seconds)
    )
    stale_jobs = db.scalars(
        select(PropertyPriceVerificationJob).where(
            PropertyPriceVerificationJob.status == "PROCESSING",
            or_(
                and_(
                    PropertyPriceVerificationJob.heartbeat_at.is_not(None),
                    PropertyPriceVerificationJob.heartbeat_at < cutoff,
                ),
                and_(
                    PropertyPriceVerificationJob.heartbeat_at.is_(None),
                    PropertyPriceVerificationJob.started_at < cutoff,
                ),
            ),
        )
    ).all()

    recovered = 0
    for job in stale_jobs:
        if job.attempt_number < job.max_attempts:
            job.status = "QUEUED"
            job.attempt_number += 1
            job.worker_id = None
            job.started_at = None
            job.heartbeat_at = None
            job.error_message = "Recovered stale price verification lock; automatically re-queued."
        else:
            job.status = "FAILED"
            job.completed_at = utc_now()
            job.error_message = "Price verification worker timed out after maximum retries."
        recovered += 1

    if recovered:
        db.commit()
    return recovered


def claim_next_queued_price_verification_job(
    db: Session, *, worker_id: str
) -> PropertyPriceVerificationJob | None:
    job = db.scalar(
        select(PropertyPriceVerificationJob)
        .where(PropertyPriceVerificationJob.status == "QUEUED")
        .order_by(PropertyPriceVerificationJob.queued_at.asc())
        .with_for_update(skip_locked=True)
        .limit(1)
    )
    if job is None:
        return None
    now = utc_now()
    job.status = "PROCESSING"
    job.worker_id = worker_id[:120]
    job.started_at = now
    job.heartbeat_at = now
    job.error_message = None
    db.commit()
    db.refresh(job)
    return job


def update_price_verification_job_heartbeat(db: Session, *, job_id: uuid.UUID) -> None:
    job = db.scalar(
        select(PropertyPriceVerificationJob).where(
            PropertyPriceVerificationJob.id == job_id,
            PropertyPriceVerificationJob.status == "PROCESSING",
        )
    )
    if job is not None:
        job.heartbeat_at = utc_now()
        db.commit()


def process_claimed_price_verification_job(
    db: Session,
    *,
    job_id: uuid.UUID,
    settings: Settings,
    engine: ConversationAnalysisEngineProtocol | None = None,
) -> PropertyPriceVerificationJob:
    job = db.scalar(
        select(PropertyPriceVerificationJob).where(
            PropertyPriceVerificationJob.id == job_id
        )
    )
    if job is None:
        raise ValueError(f"Price verification job {job_id} does not exist.")

    started_wall = time.perf_counter()
    active_engine = engine or get_default_analysis_engine()

    try:
        rec = db.scalar(
            select(AudioRecording).where(AudioRecording.id == job.audio_recording_id)
        )
        if rec is None or rec.status != "AVAILABLE":
            raise ValueError("Source recording is missing or deleted.")

        latest_tx = db.scalar(
            select(TranscriptionResult)
            .options(selectinload(TranscriptionResult.segments))
            .where(
                TranscriptionResult.audio_recording_id == rec.id,
                TranscriptionResult.company_id == rec.company_id,
            )
            .order_by(TranscriptionResult.created_at.desc())
            .limit(1)
        )
        if latest_tx is None:
            raise ValueError("No completed transcript exists for price verification.")

        latest_diar = db.scalar(
            select(SpeakerDiarizationResult)
            .options(
                selectinload(SpeakerDiarizationResult.speakers),
                selectinload(SpeakerDiarizationResult.attributed_segments),
            )
            .where(
                SpeakerDiarizationResult.audio_recording_id == rec.id,
                SpeakerDiarizationResult.company_id == rec.company_id,
            )
            .order_by(SpeakerDiarizationResult.created_at.desc())
            .limit(1)
        )

        # Execute fresh Qwen3 contextual extraction first and persist companion ConversationAnalysisResult
        segments = _assemble_analysis_input_segments(
            db, rec=rec, latest_tx=latest_tx, latest_diar=latest_diar
        )
        quality_report = validate_transcript_quality(segments)
        rule_candidates, injection_detected = extract_rule_candidates(segments)
        ai_out = active_engine.analyze_conversation(
            segments=segments,
            quality_report=quality_report,
            rule_candidates=rule_candidates,
            prompt_injection_detected=injection_detected,
            additional_speaker_detected=bool(latest_diar and latest_diar.possible_additional_speaker),
            detected_speaker_count=latest_diar.detected_speaker_count if latest_diar else None,
            settings=settings,
        )

        ajob = ConversationAnalysisJob(
            company_id=job.company_id,
            audio_recording_id=rec.id,
            transcription_result_id=latest_tx.id,
            diarization_result_id=latest_diar.id if latest_diar else None,
            requested_by_user_id=job.requested_by_user_id,
            status="COMPLETED",
            attempt_number=1,
            max_attempts=3,
            worker_id=job.worker_id or "price-verify-ai",
            model_name=ai_out.model_name,
            rule_version=ai_out.rule_version,
            prompt_version=ai_out.prompt_version,
            queued_at=utc_now(),
            started_at=utc_now(),
            heartbeat_at=utc_now(),
            completed_at=utc_now(),
            processing_duration_seconds=ai_out.processing_duration_seconds,
        )
        db.add(ajob)
        db.flush()

        ares = ConversationAnalysisResult(
            company_id=job.company_id,
            audio_recording_id=rec.id,
            analysis_job_id=ajob.id,
            transcription_result_id=latest_tx.id,
            diarization_result_id=latest_diar.id if latest_diar else None,
            customer_id=rec.customer_id,
            employee_id=rec.employee_id,
            model_name=ai_out.model_name,
            model_version=ai_out.model_version,
            rule_version=ai_out.rule_version,
            prompt_version=ai_out.prompt_version,
            processing_duration_seconds=ai_out.processing_duration_seconds,
            analysis_status=ai_out.analysis_status,
            overall_priority=ai_out.overall_priority,
            analyzed_segment_count=ai_out.analyzed_segment_count,
            total_segment_count=ai_out.total_segment_count,
            coverage_ratio=ai_out.coverage_ratio,
            chunk_count=ai_out.chunk_count,
            rejected_ungrounded_count=ai_out.rejected_ungrounded_count,
            conversation_overview=ai_out.conversation_overview,
            discussed_requirements_json=ai_out.discussed_requirements,
            mentioned_amounts_json=ai_out.mentioned_amounts,
            discussed_properties_json=ai_out.discussed_properties,
            commitments_json=ai_out.commitments,
            quality_warnings_json=ai_out.quality_warnings,
            limitations_json=ai_out.limitations,
            additional_speaker_notice=bool(latest_diar and latest_diar.possible_additional_speaker),
            prompt_injection_detected=ai_out.prompt_injection_detected,
            is_stale=False,
        )
        db.add(ares)
        db.flush()

        for f in ai_out.findings:
            db.add(
                ConversationAnalysisFinding(
                    company_id=job.company_id,
                    analysis_result_id=ares.id,
                    audio_recording_id=rec.id,
                    category=f.category,
                    review_priority=f.review_priority,
                    detection_source=f.detection_source,
                    evidence_segment_ids_json=f.evidence_segment_ids,
                    evidence_segment_indices_json=f.evidence_segment_indices,
                    exact_quote=f.exact_quote,
                    highlighted_phrase=f.highlighted_phrase,
                    start_seconds=f.start_seconds,
                    end_seconds=f.end_seconds,
                    speaker_label=f.speaker_label,
                    verified_speaker_role=f.verified_speaker_role,
                    reason=f.reason,
                    surrounding_context=f.surrounding_context,
                    alternative_interpretation=f.alternative_interpretation,
                    recommended_action=f.recommended_action,
                    review_status="PENDING_REVIEW",
                )
            )
        db.flush()
        db.refresh(ares)

        vres = _persist_verification_run(
            db,
            job=job,
            rec=rec,
            latest_tx=latest_tx,
            latest_diar=latest_diar,
            latest_analysis=ares,
            settings=settings,
        )

        elapsed = round(time.perf_counter() - started_wall, 3)
        job.conversation_analysis_result_id = ares.id
        job.status = "COMPLETED"
        job.completed_at = utc_now()
        job.heartbeat_at = job.completed_at
        job.processing_duration_seconds = elapsed
        job.error_message = None

        record_audit_log(
            db,
            action="AI_PRICE_VERIFICATION_COMPLETED",
            resource_type="PRICE_VERIFICATION_JOB",
            company_id=job.company_id,
            actor_user_id=job.requested_by_user_id,
            actor_role="SYSTEM",
            resource_id=str(job.id),
            details={
                "recording_id": str(rec.id),
                "overall_outcome": vres.overall_outcome,
                "processing_duration_seconds": elapsed,
            },
        )
        db.commit()
        from app.modules.transcription.pipeline_service import (
            on_stage_job_transition,
        )

        on_stage_job_transition(
            db,
            recording_id=rec.id,
            stage_name="PRICE_VERIFICATION",
            job_id=job.id,
            job_status="COMPLETED",
            settings=settings,
        )
    except Exception as exc:
        db.rollback()
        err_msg = _sanitized_error(exc)
        logger.exception("Price verification job %s failed cleanly: %s", job_id, err_msg)
        failed = db.scalar(
            select(PropertyPriceVerificationJob).where(PropertyPriceVerificationJob.id == job_id)
        )
        if failed is not None:
            failed.status = "FAILED"
            failed.completed_at = utc_now()
            failed.heartbeat_at = failed.completed_at
            failed.processing_duration_seconds = round(time.perf_counter() - started_wall, 3)
            failed.error_message = err_msg
            record_audit_log(
                db,
                action="AI_PRICE_VERIFICATION_FAILED",
                resource_type="PRICE_VERIFICATION_JOB",
                company_id=failed.company_id,
                actor_user_id=failed.requested_by_user_id,
                actor_role="SYSTEM",
                resource_id=str(failed.id),
                details={"error": err_msg[:200]},
            )
            db.commit()
            from app.modules.transcription.pipeline_service import (
                on_stage_job_transition,
            )

            on_stage_job_transition(
                db,
                recording_id=failed.audio_recording_id,
                stage_name="PRICE_VERIFICATION",
                job_id=failed.id,
                job_status="FAILED",
                error_message=err_msg,
                settings=settings,
            )
            db.refresh(failed)
            return failed
        raise

    db.refresh(job)
    return job


def run_price_verification_worker_iteration(
    db: Session,
    *,
    worker_id: str,
    settings: Settings,
    engine: ConversationAnalysisEngineProtocol | None = None,
) -> PropertyPriceVerificationJob | None:
    recover_stale_price_verification_jobs(db, settings=settings)
    job = claim_next_queued_price_verification_job(db, worker_id=worker_id)
    if job is None:
        return None
    return process_claimed_price_verification_job(
        db, job_id=job.id, settings=settings, engine=engine
    )
