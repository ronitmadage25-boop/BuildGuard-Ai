"""Phase 6.5 Durable Multi-Stage AI Pipeline Orchestrator, Reports, Notifications & Recovery."""

from __future__ import annotations

import logging
import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.config import Settings
from app.core.storage import get_storage_backend
from app.modules.audit.service import record_audit_log
from app.modules.calling.models import BusinessCall
from app.modules.crm.models import Customer
from app.modules.identity.models import User
from app.modules.inventory.models import (
    Project,
    ProjectFloor,
    ProjectWing,
    PropertyUnit,
)
from app.modules.transcription.analysis_schemas import ConversationAnalysisJobResponse
from app.modules.transcription.analysis_service import _assemble_analysis_input_segments
from app.modules.transcription.intelligence_schemas import (
    AdminNotificationResponse,
    AiPipelineRunResponse,
    PipelineStageResponse,
    UnifiedAiReportResponse,
)
from app.modules.transcription.models import (
    AdminNotification,
    AiPipelineRun,
    AiPipelineStage,
    AudioRecording,
    CompanyAiPreferences,
    ConversationAnalysisFinding,
    ConversationAnalysisJob,
    ConversationAnalysisResult,
    PriceVerificationFinding,
    PriceVerificationPropertyMatch,
    PriceVerificationResult,
    PropertyPriceVerificationJob,
    SpeakerDiarizationJob,
    SpeakerDiarizationResult,
    TranscriptCorrection,
    TranscriptionJob,
    TranscriptionResult,
    UnifiedAiReport,
    utc_now,
)
from app.modules.transcription.price_verification_engine import (
    COMPARABLE_QUOTE_CLASSES,
    extract_deterministic_property_clues,
    load_company_unit_catalog,
    match_properties_for_recording,
)
from app.modules.transcription.price_verification_service import (
    _assemble_normalized_statements,
    _persist_verification_run,
)
from app.modules.transcription.transcript_quality import validate_transcript_quality

logger = logging.getLogger(__name__)

PIPELINE_STAGE_SPECS: tuple[tuple[str, int, list[str]], ...] = (
    ("AUDIO_VALIDATION", 1, []),
    ("TRANSCRIPTION", 2, ["AUDIO_VALIDATION"]),
    ("SPEAKER_DIARIZATION", 3, ["AUDIO_VALIDATION", "TRANSCRIPTION"]),
    ("TRANSCRIPT_QUALITY", 4, ["TRANSCRIPTION", "SPEAKER_DIARIZATION"]),
    ("CONVERSATION_ANALYSIS", 5, ["TRANSCRIPT_QUALITY"]),
    ("PROPERTY_MATCHING", 6, ["TRANSCRIPTION", "CONVERSATION_ANALYSIS"]),
    ("PRICE_VERIFICATION", 7, ["CONVERSATION_ANALYSIS", "PROPERTY_MATCHING"]),
    ("REPORT_GENERATION", 8, ["CONVERSATION_ANALYSIS", "PRICE_VERIFICATION"]),
)

_DONE_STAGE_STATUSES = {"COMPLETED", "COMPLETED_WITH_WARNINGS", "REUSED_CACHED", "SKIPPED"}


def _sanitized_error(exc: Exception | str | None) -> str:
    if exc is None:
        return "Stage execution failed."
    cleaned = " ".join((str(exc).strip() or exc.__class__.__name__).split())
    return cleaned[:950]


def get_or_create_company_preferences(
    db: Session, *, company_id: uuid.UUID, settings: Settings
) -> CompanyAiPreferences:
    prefs = db.scalar(
        select(CompanyAiPreferences).where(CompanyAiPreferences.company_id == company_id)
    )
    if prefs is not None:
        return prefs
    prefs = CompanyAiPreferences(
        company_id=company_id,
        auto_run_pipeline_on_manual_upload=settings.ai_default_auto_pipeline_on_manual_upload,
        auto_run_pipeline_on_authorized_ingestion=settings.ai_default_auto_pipeline_on_authorized_ingestion,
        auto_generate_unified_report=True,
        auto_notify_on_completion=True,
        notify_only_high_priority_findings=False,
        max_active_pipelines_per_company=max(1, settings.ai_pipeline_max_concurrent_runs + 2),
    )
    try:
        with db.begin_nested():
            db.add(prefs)
            db.flush()
    except IntegrityError:
        prefs = db.scalar(
            select(CompanyAiPreferences).where(CompanyAiPreferences.company_id == company_id)
        )
        assert prefs is not None
    return prefs


def emit_admin_notification(
    db: Session,
    *,
    company_id: uuid.UUID,
    event_type: str,
    severity: str,
    title: str,
    message: str,
    dedup_key: str,
    audio_recording_id: uuid.UUID | None = None,
    pipeline_run_id: uuid.UUID | None = None,
    related_entity_type: str | None = None,
    related_entity_id: str | None = None,
    deep_link_path: str | None = None,
) -> AdminNotification:
    """Create a deduplicated, privacy-safe administrator notification cleanly."""
    clean_key = dedup_key[:180]
    existing = db.scalar(
        select(AdminNotification).where(
            AdminNotification.company_id == company_id,
            AdminNotification.dedup_key == clean_key,
        )
    )
    if existing is not None:
        return existing

    note = AdminNotification(
        company_id=company_id,
        audio_recording_id=audio_recording_id,
        pipeline_run_id=pipeline_run_id,
        related_entity_type=related_entity_type,
        related_entity_id=related_entity_id,
        event_type=event_type,
        severity=severity,
        title=title[:200],
        message=message[:1000],
        dedup_key=clean_key,
        deep_link_path=deep_link_path[:255] if deep_link_path else None,
    )
    try:
        with db.begin_nested():
            db.add(note)
            db.flush()
        return note
    except IntegrityError:
        existing = db.scalar(
            select(AdminNotification).where(
                AdminNotification.company_id == company_id,
                AdminNotification.dedup_key == clean_key,
            )
        )
        assert existing is not None
        return existing


def _stage_to_schema(s: AiPipelineStage) -> PipelineStageResponse:
    return PipelineStageResponse(
        id=s.id,
        stage_name=s.stage_name,  # type: ignore[arg-type]
        stage_order=s.stage_order,
        status=s.status,  # type: ignore[arg-type]
        depends_on_stages=list(s.depends_on_stages_json or []),
        related_job_id=s.related_job_id,
        related_job_type=s.related_job_type,
        input_revision_ref=s.input_revision_ref,
        output_revision_ref=s.output_revision_ref,
        reused_from_cache=s.reused_from_cache,
        retry_count=s.retry_count,
        warning_message=s.warning_message,
        error_message=s.error_message,
        started_at=s.started_at,
        completed_at=s.completed_at,
        duration_seconds=s.duration_seconds,
    )


def pipeline_run_to_schema(
    run: AiPipelineRun, *, recording_title: str | None = None
) -> AiPipelineRunResponse:
    stages = sorted(list(run.stages), key=lambda st: st.stage_order)
    return AiPipelineRunResponse(
        id=run.id,
        company_id=run.company_id,
        audio_recording_id=run.audio_recording_id,
        recording_title=recording_title
        if recording_title is not None
        else (run.audio_recording.title if run.audio_recording else None),
        requested_by_user_id=run.requested_by_user_id,
        overall_status=run.overall_status,  # type: ignore[arg-type]
        current_stage=run.current_stage,
        completed_stages_count=run.completed_stages_count,
        total_stages_count=run.total_stages_count,
        trigger_source=run.trigger_source,
        requested_language=run.requested_language,
        force_recompute=run.force_recompute,
        retry_count=run.retry_count,
        is_stale=run.is_stale,
        stale_reason=run.stale_reason,
        error_stage=run.error_stage,
        error_message=run.error_message,
        transcription_result_id=run.transcription_result_id,
        diarization_result_id=run.diarization_result_id,
        analysis_result_id=run.analysis_result_id,
        price_verification_result_id=run.price_verification_result_id,
        unified_report_id=run.unified_report_id,
        queued_at=run.queued_at,
        started_at=run.started_at,
        completed_at=run.completed_at,
        cancelled_at=run.cancelled_at,
        total_duration_seconds=run.total_duration_seconds,
        created_at=run.created_at,
        updated_at=run.updated_at,
        stages=[_stage_to_schema(s) for s in stages],
    )


def report_to_schema(r: UnifiedAiReport) -> UnifiedAiReportResponse:
    return UnifiedAiReportResponse(
        id=r.id,
        company_id=r.company_id,
        audio_recording_id=r.audio_recording_id,
        pipeline_run_id=r.pipeline_run_id,
        report_version=r.report_version,
        overall_status=r.overall_status,
        transcription_result_id=r.transcription_result_id,
        diarization_result_id=r.diarization_result_id,
        analysis_result_id=r.analysis_result_id,
        price_verification_result_id=r.price_verification_result_id,
        is_stale=r.is_stale,
        stale_reason=r.stale_reason,
        generated_at=r.generated_at,
        payload=dict(r.report_payload_json or {}),
    )


def notification_to_schema(n: AdminNotification) -> AdminNotificationResponse:
    return AdminNotificationResponse(
        id=n.id,
        company_id=n.company_id,
        audio_recording_id=n.audio_recording_id,
        pipeline_run_id=n.pipeline_run_id,
        related_entity_type=n.related_entity_type,
        related_entity_id=n.related_entity_id,
        event_type=n.event_type,  # type: ignore[arg-type]
        severity=n.severity,  # type: ignore[arg-type]
        title=n.title,
        message=n.message,
        is_read=n.is_read,
        read_by_user_id=n.read_by_user_id,
        read_at=n.read_at,
        deep_link_path=n.deep_link_path,
        created_at=n.created_at,
    )


def mark_pipelines_and_reports_stale_for_recording(
    db: Session,
    *,
    recording_id: uuid.UUID,
    company_id: uuid.UUID,
    reason: str,
) -> None:
    for r in db.scalars(
        select(UnifiedAiReport).where(
            UnifiedAiReport.audio_recording_id == recording_id,
            UnifiedAiReport.company_id == company_id,
            UnifiedAiReport.is_stale.is_(False),
        )
    ).all():
        r.is_stale = True
        r.stale_reason = reason[:255]

    for run in db.scalars(
        select(AiPipelineRun).where(
            AiPipelineRun.audio_recording_id == recording_id,
            AiPipelineRun.company_id == company_id,
            AiPipelineRun.overall_status.in_(("COMPLETED", "COMPLETED_WITH_WARNINGS", "NEEDS_ADMIN_INPUT")),
            AiPipelineRun.is_stale.is_(False),
        )
    ).all():
        run.is_stale = True
        run.stale_reason = reason[:255]


def mark_pipelines_and_reports_stale_for_unit(
    db: Session,
    *,
    unit_id: uuid.UUID,
    company_id: uuid.UUID,
    reason: str,
) -> None:
    rec_ids = db.scalars(
        select(PriceVerificationPropertyMatch.audio_recording_id)
        .where(
            PriceVerificationPropertyMatch.company_id == company_id,
            PriceVerificationPropertyMatch.property_unit_id == unit_id,
        )
        .distinct()
    ).all()
    for rid in rec_ids:
        mark_pipelines_and_reports_stale_for_recording(
            db, recording_id=rid, company_id=company_id, reason=reason
        )


def _assert_recording_eligible_for_ai(db: Session, *, rec: AudioRecording) -> None:
    if rec.status != "AVAILABLE" or not rec.object_key:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Audio recording has been deleted or purged and cannot run AI analysis.",
        )
    if rec.business_call_id is not None:
        bc = db.scalar(
            select(BusinessCall).where(
                BusinessCall.id == rec.business_call_id,
                BusinessCall.company_id == rec.company_id,
            )
        )
        if bc is not None and bc.is_simulated:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Synthetic MOCK call recordings cannot be processed automatically as real employee conversations.",
            )


def _stage_map(run: AiPipelineRun) -> dict[str, AiPipelineStage]:
    return {s.stage_name: s for s in run.stages}


def _recompute_run_counts(run: AiPipelineRun) -> None:
    done = sum(1 for s in run.stages if s.status in _DONE_STAGE_STATUSES)
    run.completed_stages_count = done


def build_and_store_unified_report(
    db: Session,
    *,
    rec: AudioRecording,
    pipeline_run: AiPipelineRun | None,
    generated_by_user_id: uuid.UUID | None,
    settings: Settings,
) -> UnifiedAiReport:
    """Assemble and persist an evidence-grounded UnifiedAiReport solely from verified PostgreSQL records."""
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
    latest_analysis = db.scalar(
        select(ConversationAnalysisResult)
        .options(selectinload(ConversationAnalysisResult.findings))
        .where(
            ConversationAnalysisResult.audio_recording_id == rec.id,
            ConversationAnalysisResult.company_id == rec.company_id,
        )
        .order_by(ConversationAnalysisResult.created_at.desc())
        .limit(1)
    )
    latest_pv = db.scalar(
        select(PriceVerificationResult)
        .options(
            selectinload(PriceVerificationResult.property_matches),
            selectinload(PriceVerificationResult.monetary_statements),
            selectinload(PriceVerificationResult.findings),
        )
        .where(
            PriceVerificationResult.audio_recording_id == rec.id,
            PriceVerificationResult.company_id == rec.company_id,
        )
        .order_by(PriceVerificationResult.created_at.desc())
        .limit(1)
    )
    customer = (
        db.scalar(
            select(Customer).where(
                Customer.id == rec.customer_id, Customer.company_id == rec.company_id
            )
        )
        if rec.customer_id
        else None
    )
    employee = (
        db.scalar(
            select(User)
            .options(selectinload(User.profile))
            .where(User.id == rec.employee_id, User.company_id == rec.company_id)
        )
        if rec.employee_id
        else None
    )

    prev_ver = (
        db.scalar(
            select(func.max(UnifiedAiReport.report_version)).where(
                UnifiedAiReport.audio_recording_id == rec.id,
                UnifiedAiReport.company_id == rec.company_id,
            )
        )
        or 0
    )
    version = int(prev_ver) + 1

    # Load unit display labels cleanly
    unit_ids = [
        uid
        for uid in (
            [m.property_unit_id for m in (latest_pv.property_matches if latest_pv else [])]
            + [f.property_unit_id for f in (latest_pv.findings if latest_pv else [])]
        )
        if uid is not None
    ]
    unit_labels: dict[uuid.UUID, str] = {}
    if unit_ids:
        rows = db.execute(
            select(PropertyUnit, Project, ProjectWing)
            .join(Project, Project.id == PropertyUnit.project_id)
            .join(ProjectWing, ProjectWing.id == PropertyUnit.wing_id)
            .where(PropertyUnit.company_id == rec.company_id, PropertyUnit.id.in_(set(unit_ids)))
        ).all()
        for u, p, w in rows:
            unit_labels[u.id] = f"{p.name} · {w.code} · {u.unit_number} ({u.property_type})"

    # Determine overall report status
    overall_report_status = "COMPLETED"
    has_warn = bool(
        (latest_analysis and (latest_analysis.quality_warnings_json or latest_analysis.is_stale or latest_analysis.analysis_status != "COMPLETED"))
        or (latest_pv and (latest_pv.overall_outcome in ("HISTORICAL_PRICE_UNAVAILABLE", "NEEDS_ADMIN_VERIFICATION", "INSUFFICIENT_PRICE_EVIDENCE") or latest_pv.is_stale))
        or (latest_diar and latest_diar.possible_additional_speaker)
    )
    if latest_pv and latest_pv.overall_outcome == "AMBIGUOUS_PROPERTY":
        has_missing_confirm = any(
            m.match_status in ("MULTIPLE_CANDIDATES", "NO_MATCH", "INSUFFICIENT_INFORMATION")
            and not m.is_admin_confirmed
            for m in latest_pv.property_matches
        )
        overall_report_status = "NEEDS_ADMIN_INPUT" if has_missing_confirm else "COMPLETED_WITH_WARNINGS"
    elif has_warn:
        overall_report_status = "COMPLETED_WITH_WARNINGS"
    elif latest_analysis is None and latest_tx is None:
        overall_report_status = "PARTIAL"

    decisions: list[dict[str, Any]] = []
    if latest_analysis:
        for f in latest_analysis.findings:
            if f.review_status != "PENDING_REVIEW":
                decisions.append(
                    {
                        "source_kind": "POLICY_CONCERN",
                        "entity_id": str(f.id),
                        "category_or_outcome": f.category,
                        "review_status": f.review_status,
                        "reviewed_by_user_id": str(f.reviewed_by_user_id) if f.reviewed_by_user_id else None,
                        "reviewed_at": f.reviewed_at.isoformat() if f.reviewed_at else None,
                        "notes": f.admin_review_notes,
                    }
                )
    if latest_pv:
        for pf in latest_pv.findings:
            if pf.review_status != "PENDING_REVIEW":
                decisions.append(
                    {
                        "source_kind": "PRICE_VERIFICATION",
                        "entity_id": str(pf.id),
                        "category_or_outcome": pf.outcome,
                        "review_status": pf.review_status,
                        "reviewed_by_user_id": str(pf.reviewed_by_user_id) if pf.reviewed_by_user_id else None,
                        "reviewed_at": pf.reviewed_at.isoformat() if pf.reviewed_at else None,
                        "notes": pf.admin_review_notes,
                    }
                )

    limitations = list(latest_analysis.limitations_json or []) if latest_analysis else []
    if latest_pv:
        for note in latest_pv.limitations_json or []:
            if note not in limitations:
                limitations.append(note)
    limitations.append(
        "Automated findings are evidence-assisted compliance indicators and never establish fraud or misconduct without human review."
    )

    payload: dict[str, Any] = {
        "recording_metadata": {
            "recording_id": str(rec.id),
            "title": rec.title,
            "source_type": rec.source_type,
            "ingestion_provider": rec.ingestion_provider,
            "recorded_at": rec.recorded_at.isoformat() if rec.recorded_at else None,
            "duration_seconds": rec.duration_seconds,
            "customer_id": str(rec.customer_id) if rec.customer_id else None,
            "customer_name": customer.full_name if customer else None,
            "employee_id": str(rec.employee_id) if rec.employee_id else None,
            "employee_name": (
                (employee.profile.full_name if employee.profile else None) or employee.email
            )
            if employee
            else None,
            "consent_confirmed": rec.consent_confirmed,
        },
        "processing_and_models": {
            "report_version": version,
            "overall_status": overall_report_status,
            "is_stale": False,
            "pipeline_run_id": str(pipeline_run.id) if pipeline_run else None,
            "transcription_model": latest_tx.model_name if latest_tx else settings.whisper_model,
            "detected_language": latest_tx.detected_language if latest_tx else None,
            "diarization_model": latest_diar.model_name if latest_diar else settings.diarization_model,
            "speaker_count": latest_diar.detected_speaker_count if latest_diar else None,
            "overlapping_speech_detected": bool(latest_diar.overlap_segment_count > 0)
            if latest_diar
            else False,
            "additional_speaker_detected": bool(latest_diar.possible_additional_speaker)
            if latest_diar
            else False,
            "analysis_model": latest_analysis.model_name if latest_analysis else settings.ollama_model,
            "rule_version": latest_analysis.rule_version if latest_analysis else settings.analysis_rule_version,
        },
        "conversation_summary": (
            latest_analysis.conversation_overview
            if latest_analysis
            else "Conversation analysis has not completed for this recording."
        ),
        "discussed_customer_requirements": list(
            latest_analysis.discussed_requirements_json or []
        )
        if latest_analysis
        else [],
        "detected_speakers": [
            {
                "speaker_label": sp.speaker_label,
                "verified_speaker_role": sp.assigned_role,
                "is_additional_speaker": sp.is_additional_speaker,
                "display_name": sp.display_name,
                "total_speaking_seconds": round(float(sp.total_speaking_seconds), 2),
                "turn_count": sp.turn_count,
            }
            for sp in (latest_diar.speakers if latest_diar else [])
        ],
        "potential_policy_concerns": [
            {
                "id": str(f.id),
                "category": f.category,
                "review_priority": f.review_priority,
                "review_status": f.review_status,
                "exact_quote": f.exact_quote,
                "reason": f.reason,
                "speaker_label": f.speaker_label,
                "verified_speaker_role": f.verified_speaker_role,
                "start_seconds": f.start_seconds,
                "end_seconds": f.end_seconds,
                "detection_source": f.detection_source,
            }
            for f in (latest_analysis.findings if latest_analysis else [])
        ],
        "evidence_timestamps": [
            {
                "kind": "POLICY_CONCERN",
                "label": f.category,
                "start_seconds": f.start_seconds,
                "end_seconds": f.end_seconds,
            }
            for f in (latest_analysis.findings if latest_analysis else [])
        ]
        + [
            {
                "kind": "PRICE_VERIFICATION",
                "label": pf.outcome,
                "start_seconds": pf.start_seconds,
                "end_seconds": pf.end_seconds,
            }
            for pf in (latest_pv.findings if latest_pv else [])
            if pf.start_seconds is not None
        ],
        "monetary_statements": [
            {
                "id": str(ms.id),
                "raw_amount_text": ms.raw_amount_text,
                "effective_amount_inr": str(
                    ms.admin_verified_amount_inr
                    if ms.admin_verified_amount_inr is not None
                    else ms.normalized_amount_inr
                )
                if (ms.admin_verified_amount_inr is not None or ms.normalized_amount_inr is not None)
                else None,
                "effective_classification": ms.admin_verified_classification or ms.classification,
                "is_corrupted_or_uncertain": ms.is_corrupted_or_uncertain,
                "exact_quote": ms.exact_quote,
                "start_seconds": ms.start_seconds,
                "end_seconds": ms.end_seconds,
                "verified_speaker_role": ms.verified_speaker_role,
                "speaker_label": ms.speaker_label,
            }
            for ms in (latest_pv.monetary_statements if latest_pv else [])
        ],
        "verified_property_matches": [
            {
                "id": str(pm.id),
                "match_status": pm.match_status,
                "match_method": pm.match_method,
                "is_admin_confirmed": pm.is_admin_confirmed,
                "property_unit_id": str(pm.property_unit_id) if pm.property_unit_id else None,
                "matched_unit_label": unit_labels.get(pm.property_unit_id) if pm.property_unit_id else None,
                "discussed_project_name": pm.discussed_project_name,
                "discussed_unit_number": pm.discussed_unit_number,
                "discussed_configuration": pm.discussed_configuration,
                "matching_evidence": list(pm.matching_evidence_json or []),
            }
            for pm in (latest_pv.property_matches if latest_pv else [])
        ],
        "applicable_price_version": {
            "pricing_version_used": latest_pv.findings[0].pricing_version_used if latest_pv and latest_pv.findings else None,
            "pricing_effective_at": (
                latest_pv.findings[0].pricing_effective_at.isoformat()
                if latest_pv and latest_pv.findings and latest_pv.findings[0].pricing_effective_at
                else None
            ),
            "comparison_date_source": latest_pv.comparison_date_source if latest_pv else None,
        },
        "price_comparisons": [
            {
                "id": str(pf.id),
                "outcome": pf.outcome,
                "review_priority": pf.review_priority,
                "review_status": pf.review_status,
                "property_display_label": unit_labels.get(pf.property_unit_id) if pf.property_unit_id else None,
                "quoted_amount": str(pf.quoted_amount) if pf.quoted_amount is not None else None,
                "expected_deal_value": str(pf.expected_deal_value) if pf.expected_deal_value is not None else None,
                "unexplained_difference": str(pf.unexplained_difference) if pf.unexplained_difference is not None else None,
                "variance_percentage": str(pf.variance_percentage) if pf.variance_percentage is not None else None,
                "explanation": pf.explanation,
                "speaker_label": pf.speaker_label,
                "start_seconds": pf.start_seconds,
                "end_seconds": pf.end_seconds,
            }
            for pf in (latest_pv.findings if latest_pv else [])
        ],
        "administrator_decisions": decisions,
        "transcript_quality_warnings": list(latest_analysis.quality_warnings_json or [])
        if latest_analysis
        else [],
        "analysis_limitations": limitations,
    }

    report = UnifiedAiReport(
        company_id=rec.company_id,
        audio_recording_id=rec.id,
        pipeline_run_id=pipeline_run.id if pipeline_run else None,
        generated_by_user_id=generated_by_user_id,
        report_version=version,
        overall_status=overall_report_status,
        transcription_result_id=latest_tx.id if latest_tx else None,
        diarization_result_id=latest_diar.id if latest_diar else None,
        analysis_result_id=latest_analysis.id if latest_analysis else None,
        price_verification_result_id=latest_pv.id if latest_pv else None,
        report_payload_json=payload,
        is_stale=False,
        stale_reason=None,
        generated_at=utc_now(),
    )
    db.add(report)
    db.flush()
    return report


def _emit_post_completion_notifications(
    db: Session,
    *,
    rec: AudioRecording,
    run: AiPipelineRun,
    prefs: CompanyAiPreferences,
    latest_analysis: ConversationAnalysisResult | None,
    latest_pv: PriceVerificationResult | None,
    quality_warnings: list[dict[str, Any]],
) -> None:
    cid = rec.company_id
    link = f"/ai-insights?recording={rec.id}"

    if quality_warnings:
        emit_admin_notification(
            db,
            company_id=cid,
            audio_recording_id=rec.id,
            pipeline_run_id=run.id,
            related_entity_type="TRANSCRIPTION_RESULT",
            related_entity_id=str(run.transcription_result_id or rec.id),
            event_type="TRANSCRIPTION_QUALITY_WARNING",
            severity="MEDIUM",
            title=f"Transcript Quality Warning: {rec.title}",
            message="Automated quality check flagged unclear segments or ambiguous currency wording. Replay audio before relying on automated text.",
            dedup_key=f"quality_warn:{rec.id}:{run.transcription_result_id or 'none'}",
            deep_link_path=f"{link}&tab=transcript",
        )

    if latest_analysis:
        for f in latest_analysis.findings:
            if f.review_priority == "HIGH" or not prefs.notify_only_high_priority_findings:
                if f.review_priority == "HIGH":
                    emit_admin_notification(
                        db,
                        company_id=cid,
                        audio_recording_id=rec.id,
                        pipeline_run_id=run.id,
                        related_entity_type="ANALYSIS_FINDING",
                        related_entity_id=str(f.id),
                        event_type="HIGH_PRIORITY_FINDING",
                        severity="HIGH",
                        title=f"High-Priority Policy Alert: {f.category.replace('_', ' ')}",
                        message=f"Review flagged segment at {f.start_seconds:.1f}s in recording '{rec.title}'. Open Recording Workspace to inspect evidence.",
                        dedup_key=f"finding_high:{f.id}",
                        deep_link_path=f"{link}&tab=analysis",
                    )

    if latest_pv:
        for pf in latest_pv.findings:
            if pf.outcome in (
                "POTENTIAL_OVERQUOTE",
                "POTENTIAL_UNAUTHORIZED_DISCOUNT",
                "UNVERIFIED_ADDITIONAL_CHARGE",
            ):
                emit_admin_notification(
                    db,
                    company_id=cid,
                    audio_recording_id=rec.id,
                    pipeline_run_id=run.id,
                    related_entity_type="PRICE_VERIFICATION_FINDING",
                    related_entity_id=str(pf.id),
                    event_type="PRICE_DISCREPANCY_ALERT",
                    severity="HIGH" if pf.review_priority == "HIGH" else "MEDIUM",
                    title=f"Potential Price Discrepancy: {pf.outcome.replace('_', ' ')}",
                    message=f"Database ledger comparison flagged a potential variance in '{rec.title}'. Human review is required.",
                    dedup_key=f"price_disc:{pf.id}",
                    deep_link_path=f"{link}&tab=verification",
                )

    if prefs.auto_notify_on_completion and run.overall_status in ("COMPLETED", "COMPLETED_WITH_WARNINGS"):
        emit_admin_notification(
            db,
            company_id=cid,
            audio_recording_id=rec.id,
            pipeline_run_id=run.id,
            related_entity_type="AI_PIPELINE_RUN",
            related_entity_id=str(run.id),
            event_type="AI_ANALYSIS_COMPLETED",
            severity="INFO",
            title=f"AI Intelligence Complete: {rec.title}",
            message=f"All applicable stages finished ({run.overall_status.replace('_', ' ').lower()}). Ready for review.",
            dedup_key=f"pipeline_done:{run.id}",
            deep_link_path=link,
        )


def start_complete_pipeline_for_recording(
    db: Session,
    *,
    admin_user: User | None,
    company_id: uuid.UUID,
    recording_id: uuid.UUID,
    requested_language: str = "auto",
    force_recompute: bool = False,
    trigger_source: str = "MANUAL_PIPELINE",
    settings: Settings,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> AiPipelineRunResponse:
    """Create and immediately advance a durable 8-stage automated AI pipeline run."""
    if not settings.ai_pipeline_enabled:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Automated AI pipeline orchestration is disabled.",
        )

    rec = db.scalar(
        select(AudioRecording).where(
            AudioRecording.id == recording_id,
            AudioRecording.company_id == company_id,
        )
    )
    if rec is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Audio recording not found."
        )
    _assert_recording_eligible_for_ai(db, rec=rec)

    active_existing = db.scalar(
        select(AiPipelineRun)
        .options(selectinload(AiPipelineRun.stages), selectinload(AiPipelineRun.audio_recording))
        .where(
            AiPipelineRun.audio_recording_id == rec.id,
            AiPipelineRun.company_id == company_id,
            AiPipelineRun.overall_status.in_(("QUEUED", "PROCESSING")),
        )
        .order_by(AiPipelineRun.created_at.desc())
        .limit(1)
    )
    if active_existing is not None and not force_recompute:
        return pipeline_run_to_schema(active_existing, recording_title=rec.title)

    prefs = get_or_create_company_preferences(db, company_id=company_id, settings=settings)
    active_company_runs = db.scalar(
        select(func.count(AiPipelineRun.id)).where(
            AiPipelineRun.company_id == company_id,
            AiPipelineRun.overall_status.in_(("QUEUED", "PROCESSING")),
        )
    ) or 0
    if int(active_company_runs) >= max(1, prefs.max_active_pipelines_per_company) and not force_recompute:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Company limit of {prefs.max_active_pipelines_per_company} active AI pipelines reached. Wait until a run completes or adjust AI preferences.",
        )

    lang = (requested_language or "auto").strip().lower() or "auto"
    run = AiPipelineRun(
        company_id=company_id,
        audio_recording_id=rec.id,
        requested_by_user_id=admin_user.id if admin_user else rec.uploaded_by_user_id,
        overall_status="QUEUED",
        current_stage="AUDIO_VALIDATION",
        completed_stages_count=0,
        total_stages_count=len(PIPELINE_STAGE_SPECS),
        trigger_source=trigger_source,
        requested_language=lang,
        force_recompute=bool(force_recompute),
        queued_at=utc_now(),
        started_at=utc_now(),
    )
    db.add(run)
    db.flush()

    for name, order, deps in PIPELINE_STAGE_SPECS:
        db.add(
            AiPipelineStage(
                pipeline_run_id=run.id,
                company_id=company_id,
                audio_recording_id=rec.id,
                stage_name=name,
                stage_order=order,
                status="PENDING",
                depends_on_stages_json=list(deps),
            )
        )
    db.flush()

    record_audit_log(
        db,
        action="AI_PIPELINE_STARTED",
        resource_type="AI_PIPELINE_RUN",
        company_id=company_id,
        actor_user_id=admin_user.id if admin_user else None,
        actor_role="ADMIN" if admin_user else "SYSTEM",
        resource_id=str(run.id),
        ip_address=ip_address,
        user_agent=user_agent,
        details={
            "recording_id": str(rec.id),
            "trigger_source": trigger_source,
            "force_recompute": bool(force_recompute),
        },
    )

    run = advance_pipeline_run(db, pipeline_run_id=run.id, settings=settings)
    db.commit()
    db.refresh(run)
    return pipeline_run_to_schema(run, recording_title=rec.title)


def advance_pipeline_run(
    db: Session,
    *,
    pipeline_run_id: uuid.UUID,
    settings: Settings,
) -> AiPipelineRun:
    """Advance an AiPipelineRun deterministically until it awaits an async worker job, admin input, or completes."""
    run = db.scalar(
        select(AiPipelineRun)
        .options(selectinload(AiPipelineRun.stages), selectinload(AiPipelineRun.audio_recording))
        .where(AiPipelineRun.id == pipeline_run_id)
    )
    if run is None:
        raise HTTPException(status_code=404, detail="Pipeline run not found.")

    if run.overall_status in ("CANCELLED", "COMPLETED", "COMPLETED_WITH_WARNINGS"):
        return run

    rec = run.audio_recording
    if rec is None or rec.status != "AVAILABLE":
        run.overall_status = "FAILED"
        run.error_stage = run.current_stage
        run.error_message = "Associated audio recording is deleted or missing."
        run.completed_at = utc_now()
        return run

    stages = _stage_map(run)
    prefs = get_or_create_company_preferences(db, company_id=run.company_id, settings=settings)
    requester_id = run.requested_by_user_id or rec.uploaded_by_user_id
    run.overall_status = "PROCESSING"

    # ------------------------------------------------------------------
    # Stage 1: AUDIO_VALIDATION
    # ------------------------------------------------------------------
    s1 = stages["AUDIO_VALIDATION"]
    if s1.status not in _DONE_STAGE_STATUSES:
        run.current_stage = "AUDIO_VALIDATION"
        s1.started_at = s1.started_at or utc_now()
        t0 = utc_now()
        try:
            if not rec.consent_confirmed:
                raise RuntimeError("Recording authorization/consent confirmation is missing.")
            if not rec.object_key:
                raise FileNotFoundError("Recording storage object key is missing.")
            storage = get_storage_backend(settings)
            raw_bytes = storage.read_bytes(rec.object_key)
            if not raw_bytes or float(rec.duration_seconds or 0.0) <= 0.0:
                raise RuntimeError("Audio file contains zero readable duration.")
            s1.status = "COMPLETED"
            s1.output_revision_ref = rec.sha256_checksum[:24] if rec.sha256_checksum else str(rec.id)
            s1.completed_at = utc_now()
            s1.duration_seconds = round((s1.completed_at - (s1.started_at or t0)).total_seconds(), 3)
            s1.error_message = None
        except Exception as exc:
            err = _sanitized_error(exc)
            s1.status = "FAILED"
            s1.error_message = err
            s1.completed_at = utc_now()
            run.overall_status = "FAILED"
            run.error_stage = "AUDIO_VALIDATION"
            run.error_message = err
            run.completed_at = utc_now()
            emit_admin_notification(
                db,
                company_id=run.company_id,
                audio_recording_id=rec.id,
                pipeline_run_id=run.id,
                related_entity_type="AUDIO_RECORDING",
                related_entity_id=str(rec.id),
                event_type="RECORDING_RETRIEVAL_FAILURE",
                severity="HIGH",
                title=f"Recording Validation Failed: {rec.title}",
                message=err[:400],
                dedup_key=f"audio_val_fail:{run.id}:{s1.retry_count}",
                deep_link_path=f"/ai-insights?recording={rec.id}",
            )
            _recompute_run_counts(run)
            return run

    # ------------------------------------------------------------------
    # Stage 2: TRANSCRIPTION
    # ------------------------------------------------------------------
    s2 = stages["TRANSCRIPTION"]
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
    if s2.status not in _DONE_STAGE_STATUSES:
        run.current_stage = "TRANSCRIPTION"
        existing_tx_job = (
            db.scalar(
                select(TranscriptionJob).where(TranscriptionJob.id == uuid.UUID(s2.related_job_id))
            )
            if s2.related_job_id
            else None
        )
        if existing_tx_job and existing_tx_job.status == "COMPLETED" and latest_tx is not None:
            s2.status = "COMPLETED"
            s2.output_revision_ref = str(latest_tx.id)
            s2.completed_at = existing_tx_job.completed_at or utc_now()
            s2.duration_seconds = existing_tx_job.processing_duration_seconds
            run.transcription_result_id = latest_tx.id
        elif existing_tx_job and existing_tx_job.status == "FAILED":
            s2.status = "FAILED"
            s2.error_message = existing_tx_job.error_message or "Transcription job failed."
            s2.completed_at = existing_tx_job.completed_at or utc_now()
            run.overall_status = "FAILED"
            run.error_stage = "TRANSCRIPTION"
            run.error_message = s2.error_message
            emit_admin_notification(
                db,
                company_id=run.company_id,
                audio_recording_id=rec.id,
                pipeline_run_id=run.id,
                related_entity_type="TRANSCRIPTION_JOB",
                related_entity_id=str(existing_tx_job.id),
                event_type="AI_PROCESSING_FAILURE",
                severity="HIGH",
                title=f"Transcription Failed: {rec.title}",
                message=f"Local transcription stage failed: {(s2.error_message or '')[:220]}",
                dedup_key=f"stage_fail:{run.id}:TRANSCRIPTION:{existing_tx_job.id}",
                deep_link_path=f"/ai-insights?recording={rec.id}",
            )
            _recompute_run_counts(run)
            return run
        elif latest_tx is not None and not s2.related_job_id and not (run.force_recompute or s2.retry_count > 0):
            s2.status = "REUSED_CACHED"
            s2.reused_from_cache = True
            s2.output_revision_ref = str(latest_tx.id)
            s2.started_at = s2.started_at or latest_tx.created_at
            s2.completed_at = utc_now()
            s2.duration_seconds = 0.0
            run.transcription_result_id = latest_tx.id
        else:
            active_tx = db.scalar(
                select(TranscriptionJob).where(
                    TranscriptionJob.audio_recording_id == rec.id,
                    TranscriptionJob.status.in_(("QUEUED", "PROCESSING")),
                )
            )
            if active_tx is None:
                active_tx = TranscriptionJob(
                    company_id=rec.company_id,
                    audio_recording_id=rec.id,
                    requested_by_user_id=requester_id,
                    status="QUEUED",
                    attempt_number=1,
                    max_attempts=max(1, settings.transcription_max_retries),
                    model_name=settings.whisper_model,
                    device=settings.whisper_device,
                    compute_type=settings.whisper_compute_type,
                    requested_language=run.requested_language,
                    queued_at=utc_now(),
                )
                db.add(active_tx)
                db.flush()
            s2.status = "PROCESSING" if active_tx.status == "PROCESSING" else "QUEUED"
            s2.related_job_id = str(active_tx.id)
            s2.related_job_type = "TranscriptionJob"
            s2.started_at = s2.started_at or active_tx.started_at or utc_now()
            _recompute_run_counts(run)
            return run
    elif latest_tx is not None:
        run.transcription_result_id = latest_tx.id

    # ------------------------------------------------------------------
    # Stage 3: SPEAKER_DIARIZATION
    # ------------------------------------------------------------------
    s3 = stages["SPEAKER_DIARIZATION"]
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
    if s3.status not in _DONE_STAGE_STATUSES:
        run.current_stage = "SPEAKER_DIARIZATION"
        diar_matches_tx = bool(
            latest_diar is not None
            and latest_tx is not None
            and latest_diar.transcription_result_id == latest_tx.id
        )
        existing_dj = (
            db.scalar(
                select(SpeakerDiarizationJob).where(
                    SpeakerDiarizationJob.id == uuid.UUID(s3.related_job_id)
                )
            )
            if s3.related_job_id
            else None
        )
        if not settings.diarization_enabled:
            s3.status = "SKIPPED"
            s3.warning_message = "Speaker diarization is disabled by server config; proceeding with single transcript."
            s3.completed_at = utc_now()
        elif existing_dj and existing_dj.status == "COMPLETED" and latest_diar is not None:
            s3.status = "COMPLETED"
            s3.input_revision_ref = str(latest_tx.id) if latest_tx else None
            s3.output_revision_ref = str(latest_diar.id)
            s3.completed_at = existing_dj.completed_at or utc_now()
            s3.duration_seconds = existing_dj.processing_duration_seconds
            run.diarization_result_id = latest_diar.id
        elif existing_dj and existing_dj.status == "FAILED":
            s3.status = "FAILED"
            s3.error_message = existing_dj.error_message or "Speaker diarization failed."
            s3.completed_at = existing_dj.completed_at or utc_now()
            run.overall_status = "FAILED"
            run.error_stage = "SPEAKER_DIARIZATION"
            run.error_message = s3.error_message
            emit_admin_notification(
                db,
                company_id=run.company_id,
                audio_recording_id=rec.id,
                pipeline_run_id=run.id,
                related_entity_type="SPEAKER_DIARIZATION_JOB",
                related_entity_id=str(existing_dj.id),
                event_type="AI_PROCESSING_FAILURE",
                severity="HIGH",
                title=f"Speaker Diarization Failed: {rec.title}",
                message=f"Speaker diarization stage failed: {(s3.error_message or '')[:220]}",
                dedup_key=f"stage_fail:{run.id}:SPEAKER_DIARIZATION:{existing_dj.id}",
                deep_link_path=f"/ai-insights?recording={rec.id}",
            )
            _recompute_run_counts(run)
            return run
        elif diar_matches_tx and not s3.related_job_id and not (run.force_recompute or s3.retry_count > 0):
            assert latest_diar is not None
            s3.status = "REUSED_CACHED"
            s3.reused_from_cache = True
            s3.input_revision_ref = str(latest_tx.id) if latest_tx else None
            s3.output_revision_ref = str(latest_diar.id)
            s3.started_at = s3.started_at or latest_diar.created_at
            s3.completed_at = utc_now()
            s3.duration_seconds = 0.0
            run.diarization_result_id = latest_diar.id
        else:
            active_dj = db.scalar(
                select(SpeakerDiarizationJob).where(
                    SpeakerDiarizationJob.audio_recording_id == rec.id,
                    SpeakerDiarizationJob.status.in_(("QUEUED", "PROCESSING")),
                )
            )
            if active_dj is None:
                active_dj = SpeakerDiarizationJob(
                    company_id=rec.company_id,
                    audio_recording_id=rec.id,
                    transcription_result_id=latest_tx.id if latest_tx else None,
                    requested_by_user_id=requester_id,
                    status="QUEUED",
                    attempt_number=1,
                    max_attempts=max(1, settings.diarization_max_retries),
                    model_name=settings.diarization_model,
                    device=settings.diarization_device,
                    auto_speaker_count=settings.diarization_auto_speaker_count,
                    min_speakers=settings.diarization_default_min_speakers,
                    max_speakers=settings.diarization_default_max_speakers,
                    queued_at=utc_now(),
                )
                db.add(active_dj)
                db.flush()
            s3.status = "PROCESSING" if active_dj.status == "PROCESSING" else "QUEUED"
            s3.related_job_id = str(active_dj.id)
            s3.related_job_type = "SpeakerDiarizationJob"
            s3.input_revision_ref = str(latest_tx.id) if latest_tx else None
            s3.started_at = s3.started_at or active_dj.started_at or utc_now()
            _recompute_run_counts(run)
            return run
    elif latest_diar is not None:
        run.diarization_result_id = latest_diar.id

    # ------------------------------------------------------------------
    # Stage 4: TRANSCRIPT_QUALITY
    # ------------------------------------------------------------------
    assert latest_tx is not None
    segments = _assemble_analysis_input_segments(
        db, rec=rec, latest_tx=latest_tx, latest_diar=latest_diar
    )
    quality_report = validate_transcript_quality(segments)
    s4 = stages["TRANSCRIPT_QUALITY"]
    if s4.status not in _DONE_STAGE_STATUSES:
        run.current_stage = "TRANSCRIPT_QUALITY"
        s4.started_at = s4.started_at or utc_now()
        s4.input_revision_ref = str(latest_tx.id)
        if not quality_report.is_sufficient_for_analysis or quality_report.warnings or quality_report.ambiguous_monetary_notes:
            s4.status = "COMPLETED_WITH_WARNINGS"
            msgs = [w.message for w in quality_report.warnings[:2]] + list(quality_report.ambiguous_monetary_notes[:2])
            s4.warning_message = " | ".join(msgs)[:500] or "Transcript quality checks flagged potential issues."
        else:
            s4.status = "COMPLETED"
        s4.output_revision_ref = f"segs={len(segments)};sufficient={quality_report.is_sufficient_for_analysis}"
        s4.completed_at = utc_now()
        s4.duration_seconds = round((s4.completed_at - s4.started_at).total_seconds(), 3)

    # ------------------------------------------------------------------
    # Stage 5: CONVERSATION_ANALYSIS
    # ------------------------------------------------------------------
    s5 = stages["CONVERSATION_ANALYSIS"]
    latest_analysis = db.scalar(
        select(ConversationAnalysisResult)
        .options(selectinload(ConversationAnalysisResult.findings))
        .where(
            ConversationAnalysisResult.audio_recording_id == rec.id,
            ConversationAnalysisResult.company_id == rec.company_id,
        )
        .order_by(ConversationAnalysisResult.created_at.desc())
        .limit(1)
    )
    if s5.status not in _DONE_STAGE_STATUSES:
        run.current_stage = "CONVERSATION_ANALYSIS"
        analysis_valid = bool(
            latest_analysis is not None
            and not latest_analysis.is_stale
            and latest_analysis.transcription_result_id == latest_tx.id
        )
        existing_aj = (
            db.scalar(
                select(ConversationAnalysisJob).where(
                    ConversationAnalysisJob.id == uuid.UUID(s5.related_job_id)
                )
            )
            if s5.related_job_id
            else None
        )
        if not settings.ai_analysis_enabled:
            s5.status = "SKIPPED"
            s5.warning_message = "Contextual conversation analysis is disabled."
            s5.completed_at = utc_now()
        elif existing_aj and existing_aj.status == "COMPLETED" and latest_analysis is not None:
            s5.status = (
                "COMPLETED_WITH_WARNINGS"
                if latest_analysis.analysis_status != "COMPLETED"
                else "COMPLETED"
            )
            s5.input_revision_ref = str(latest_tx.id)
            s5.output_revision_ref = str(latest_analysis.id)
            s5.completed_at = existing_aj.completed_at or utc_now()
            s5.duration_seconds = existing_aj.processing_duration_seconds
            run.analysis_result_id = latest_analysis.id
        elif existing_aj and existing_aj.status == "FAILED":
            s5.status = "FAILED"
            s5.error_message = existing_aj.error_message or "Conversation analysis failed."
            s5.completed_at = existing_aj.completed_at or utc_now()
            run.overall_status = "FAILED"
            run.error_stage = "CONVERSATION_ANALYSIS"
            run.error_message = s5.error_message
            emit_admin_notification(
                db,
                company_id=run.company_id,
                audio_recording_id=rec.id,
                pipeline_run_id=run.id,
                related_entity_type="CONVERSATION_ANALYSIS_JOB",
                related_entity_id=str(existing_aj.id),
                event_type="AI_PROCESSING_FAILURE",
                severity="HIGH",
                title=f"Conversation Analysis Failed: {rec.title}",
                message=f"Qwen3 conversation analysis stage failed: {(s5.error_message or '')[:220]}",
                dedup_key=f"stage_fail:{run.id}:CONVERSATION_ANALYSIS:{existing_aj.id}",
                deep_link_path=f"/ai-insights?recording={rec.id}",
            )
            _recompute_run_counts(run)
            return run
        elif analysis_valid and not s5.related_job_id and not (run.force_recompute or s5.retry_count > 0):
            assert latest_analysis is not None
            s5.status = (
                "COMPLETED_WITH_WARNINGS"
                if latest_analysis.analysis_status != "COMPLETED"
                else "REUSED_CACHED"
            )
            s5.reused_from_cache = True
            s5.input_revision_ref = str(latest_tx.id)
            s5.output_revision_ref = str(latest_analysis.id)
            s5.started_at = s5.started_at or latest_analysis.created_at
            s5.completed_at = utc_now()
            s5.duration_seconds = 0.0
            run.analysis_result_id = latest_analysis.id
        else:
            active_aj = db.scalar(
                select(ConversationAnalysisJob).where(
                    ConversationAnalysisJob.audio_recording_id == rec.id,
                    ConversationAnalysisJob.status.in_(("QUEUED", "PROCESSING")),
                )
            )
            if active_aj is None:
                active_aj = ConversationAnalysisJob(
                    company_id=rec.company_id,
                    audio_recording_id=rec.id,
                    transcription_result_id=latest_tx.id,
                    diarization_result_id=latest_diar.id if latest_diar else None,
                    requested_by_user_id=requester_id,
                    status="QUEUED",
                    attempt_number=1,
                    max_attempts=max(1, settings.analysis_max_retries),
                    model_name=settings.ollama_model,
                    rule_version=settings.analysis_rule_version,
                    prompt_version=settings.analysis_prompt_version,
                    queued_at=utc_now(),
                )
                db.add(active_aj)
                db.flush()
            s5.status = "PROCESSING" if active_aj.status == "PROCESSING" else "QUEUED"
            s5.related_job_id = str(active_aj.id)
            s5.related_job_type = "ConversationAnalysisJob"
            s5.input_revision_ref = str(latest_tx.id)
            s5.started_at = s5.started_at or active_aj.started_at or utc_now()
            _recompute_run_counts(run)
            return run
    elif latest_analysis is not None:
        run.analysis_result_id = latest_analysis.id

    # ------------------------------------------------------------------
    # Stages 6 & 7: PROPERTY_MATCHING & PRICE_VERIFICATION (deterministic DB-grounded)
    # ------------------------------------------------------------------
    s6 = stages["PROPERTY_MATCHING"]
    s7 = stages["PRICE_VERIFICATION"]

    latest_pv = db.scalar(
        select(PriceVerificationResult)
        .options(
            selectinload(PriceVerificationResult.property_matches),
            selectinload(PriceVerificationResult.monetary_statements),
            selectinload(PriceVerificationResult.findings),
        )
        .where(
            PriceVerificationResult.audio_recording_id == rec.id,
            PriceVerificationResult.company_id == rec.company_id,
        )
        .order_by(PriceVerificationResult.created_at.desc())
        .limit(1)
    )

    pv_reusable = bool(
        latest_pv is not None
        and not latest_pv.is_stale
        and latest_pv.transcription_result_id == latest_tx.id
        and (latest_analysis is None or latest_pv.analysis_result_id == latest_analysis.id)
        and not (run.force_recompute or s6.retry_count > 0 or s7.retry_count > 0)
    )

    if s6.status not in _DONE_STAGE_STATUSES or s7.status not in _DONE_STAGE_STATUSES:
        run.current_stage = "PROPERTY_MATCHING"
        if not settings.price_verification_enabled:
            s6.status = "SKIPPED"
            s6.completed_at = utc_now()
            s7.status = "SKIPPED"
            s7.completed_at = utc_now()
        else:
            # Reuse prior admin-confirmed property unit(s) + statement overrides if on same transcript
            confirmed_ids = (
                [
                    m.property_unit_id
                    for m in latest_pv.property_matches
                    if m.is_admin_confirmed and m.property_unit_id is not None
                ]
                if latest_pv and latest_pv.transcription_result_id == latest_tx.id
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
                    for s in latest_pv.monetary_statements
                    if s.evidence_segment_indices_json
                    and (
                        s.admin_verified_amount_inr is not None
                        or s.admin_verified_classification is not None
                        or s.is_excluded_from_comparison
                    )
                }
                if latest_pv and latest_pv.transcription_result_id == latest_tx.id
                else None
            )

            catalog = load_company_unit_catalog(db, company_id=rec.company_id)
            raw_statements = _assemble_normalized_statements(
                segments=segments, latest_analysis=latest_analysis
            )
            has_comparable_quote = any(
                st.classification in COMPARABLE_QUOTE_CLASSES
                and not st.is_negated_or_hypothetical
                for st in raw_statements
            )
            specs = extract_deterministic_property_clues(
                segments=segments,
                catalog=catalog,
                existing_specs=list(latest_analysis.discussed_properties_json or [])
                if latest_analysis
                else [],
            )
            matches_eval = match_properties_for_recording(
                db,
                recording=rec,
                segments=segments,
                specs=specs,
                admin_confirmed_unit_ids=confirmed_ids,
            )

            t_m_start = s6.started_at or utc_now()
            s6.started_at = t_m_start
            s6.input_revision_ref = str(latest_analysis.id) if latest_analysis else str(latest_tx.id)

            if not catalog:
                # Missing inventory NEVER blocks transcription, diarization or conversation analysis!
                s6.status = "COMPLETED_WITH_WARNINGS"
                s6.warning_message = "No property units in inventory yet. Add property units to verify quoted rates."
                s6.output_revision_ref = "NO_PROPERTY_INVENTORY"
                s6.completed_at = utc_now()
                s6.duration_seconds = round((s6.completed_at - t_m_start).total_seconds(), 3)
            elif has_comparable_quote and any(
                m.match_status in ("MULTIPLE_CANDIDATES", "NO_MATCH", "INSUFFICIENT_INFORMATION")
                for m in matches_eval
            ):
                # Persist snapshot so candidate list is immediately visible in Admin Web / Mobile!
                if not pv_reusable:
                    pv_job = PropertyPriceVerificationJob(
                        company_id=rec.company_id,
                        audio_recording_id=rec.id,
                        conversation_analysis_result_id=latest_analysis.id if latest_analysis else None,
                        transcription_result_id=latest_tx.id,
                        requested_by_user_id=requester_id,
                        status="COMPLETED",
                        attempt_number=1,
                        max_attempts=1,
                        queued_at=utc_now(),
                        started_at=utc_now(),
                        completed_at=utc_now(),
                        processing_duration_seconds=0.0,
                    )
                    db.add(pv_job)
                    db.flush()
                    latest_pv = _persist_verification_run(
                        db,
                        job=pv_job,
                        rec=rec,
                        latest_tx=latest_tx,
                        latest_diar=latest_diar,
                        latest_analysis=latest_analysis,
                        settings=settings,
                        admin_confirmed_unit_ids=confirmed_ids,
                        comparison_date_override=latest_pv.comparison_date_override if latest_pv else None,
                        statement_overrides=stmt_overrides,
                    )
                    s7.related_job_id = str(pv_job.id)
                    s7.related_job_type = "PropertyPriceVerificationJob"
                run.price_verification_result_id = latest_pv.id if latest_pv else None
                s6.status = "NEEDS_ADMIN_INPUT"
                s6.warning_message = "Property could not be unambiguously matched; administrator confirmation is required before price verification."
                s6.output_revision_ref = f"CANDIDATES={len(matches_eval[0].candidate_units) if matches_eval else 0}"
                s6.completed_at = None
                run.overall_status = "NEEDS_ADMIN_INPUT"
                run.current_stage = "PROPERTY_MATCHING"

                cand_cnt = sum(len(m.candidate_units) for m in matches_eval)
                emit_admin_notification(
                    db,
                    company_id=run.company_id,
                    audio_recording_id=rec.id,
                    pipeline_run_id=run.id,
                    related_entity_type="PRICE_VERIFICATION_RESULT",
                    related_entity_id=str(latest_pv.id) if latest_pv else str(rec.id),
                    event_type="ADMIN_PROPERTY_CONFIRMATION_REQUIRED",
                    severity="MEDIUM",
                    title=f"Confirm Property Match: {rec.title}",
                    message=f"Conversation analysis is complete. Confirm which property unit ({cand_cnt} candidate(s)) applies to resume price verification.",
                    dedup_key=f"confirm_prop:{rec.id}:{latest_pv.id if latest_pv else run.id}",
                    deep_link_path=f"/ai-insights?recording={rec.id}&tab=verification",
                )
                _recompute_run_counts(run)
                return run
            else:
                s6.status = "COMPLETED"
                matched_lbls = [
                    str(m.matched_unit.unit.unit_number)
                    for m in matches_eval
                    if m.matched_unit is not None
                ]
                s6.output_revision_ref = ",".join(matched_lbls) or "NO_QUOTE_TO_MATCH"
                s6.completed_at = utc_now()
                s6.duration_seconds = round((s6.completed_at - t_m_start).total_seconds(), 3)

            # Execute or reuse deterministic Price Verification stage
            run.current_stage = "PRICE_VERIFICATION"
            t_p_start = s7.started_at or utc_now()
            s7.started_at = t_p_start
            s7.input_revision_ref = str(latest_analysis.id) if latest_analysis else str(latest_tx.id)
            if pv_reusable and latest_pv is not None:
                s7.status = (
                    "COMPLETED_WITH_WARNINGS"
                    if latest_pv.overall_outcome in ("HISTORICAL_PRICE_UNAVAILABLE", "NEEDS_ADMIN_VERIFICATION", "AMBIGUOUS_PROPERTY")
                    else "REUSED_CACHED"
                )
                s7.reused_from_cache = True
                s7.output_revision_ref = str(latest_pv.id)
                s7.completed_at = utc_now()
                s7.duration_seconds = 0.0
                run.price_verification_result_id = latest_pv.id
            else:
                pv_job = PropertyPriceVerificationJob(
                    company_id=rec.company_id,
                    audio_recording_id=rec.id,
                    conversation_analysis_result_id=latest_analysis.id if latest_analysis else None,
                    transcription_result_id=latest_tx.id,
                    requested_by_user_id=requester_id,
                    status="COMPLETED",
                    attempt_number=1,
                    max_attempts=1,
                    queued_at=utc_now(),
                    started_at=utc_now(),
                )
                db.add(pv_job)
                db.flush()
                latest_pv = _persist_verification_run(
                    db,
                    job=pv_job,
                    rec=rec,
                    latest_tx=latest_tx,
                    latest_diar=latest_diar,
                    latest_analysis=latest_analysis,
                    settings=settings,
                    admin_confirmed_unit_ids=confirmed_ids,
                    comparison_date_override=latest_pv.comparison_date_override if latest_pv else None,
                    statement_overrides=stmt_overrides,
                )
                pv_job.completed_at = utc_now()
                pv_job.processing_duration_seconds = round(
                    (pv_job.completed_at - (pv_job.started_at or t_p_start)).total_seconds(), 3
                )
                s7.related_job_id = str(pv_job.id)
                s7.related_job_type = "PropertyPriceVerificationJob"
                s7.output_revision_ref = str(latest_pv.id)
                s7.completed_at = utc_now()
                s7.duration_seconds = pv_job.processing_duration_seconds
                s7.status = (
                    "COMPLETED_WITH_WARNINGS"
                    if latest_pv.overall_outcome in ("HISTORICAL_PRICE_UNAVAILABLE", "NEEDS_ADMIN_VERIFICATION", "AMBIGUOUS_PROPERTY")
                    else "COMPLETED"
                )
                if latest_pv.overall_outcome in ("HISTORICAL_PRICE_UNAVAILABLE", "NEEDS_ADMIN_VERIFICATION", "AMBIGUOUS_PROPERTY"):
                    s7.warning_message = (latest_pv.limitations_json or ["Review price verification details."])[0]
                run.price_verification_result_id = latest_pv.id

    # ------------------------------------------------------------------
    # Stage 8: REPORT_GENERATION
    # ------------------------------------------------------------------
    s8 = stages["REPORT_GENERATION"]
    run.current_stage = "REPORT_GENERATION"
    if prefs.auto_generate_unified_report:
        t_r_start = s8.started_at or utc_now()
        s8.started_at = t_r_start
        report = build_and_store_unified_report(
            db,
            rec=rec,
            pipeline_run=run,
            generated_by_user_id=requester_id,
            settings=settings,
        )
        run.unified_report_id = report.id
        s8.status = "COMPLETED"
        s8.output_revision_ref = f"report-v{report.report_version}"
        s8.completed_at = utc_now()
        s8.duration_seconds = round((s8.completed_at - t_r_start).total_seconds(), 3)
    else:
        s8.status = "SKIPPED"
        s8.completed_at = utc_now()

    has_any_warning = any(
        st.status == "COMPLETED_WITH_WARNINGS" for st in run.stages
    ) or (latest_diar is not None and bool(latest_diar.possible_additional_speaker))
    run.overall_status = "COMPLETED_WITH_WARNINGS" if has_any_warning else "COMPLETED"
    run.current_stage = "COMPLETED"
    run.is_stale = False
    run.stale_reason = None
    run.error_stage = None
    run.error_message = None
    run.completed_at = utc_now()
    if run.started_at is not None:
        run.total_duration_seconds = round(
            (run.completed_at - run.started_at).total_seconds(), 3
        )
    _recompute_run_counts(run)

    _emit_post_completion_notifications(
        db,
        rec=rec,
        run=run,
        prefs=prefs,
        latest_analysis=latest_analysis,
        latest_pv=latest_pv,
        quality_warnings=[{"message": w.message} for w in quality_report.warnings],
    )

    record_audit_log(
        db,
        action="AI_PIPELINE_COMPLETED",
        resource_type="AI_PIPELINE_RUN",
        company_id=run.company_id,
        actor_user_id=requester_id,
        actor_role="SYSTEM",
        resource_id=str(run.id),
        details={
            "recording_id": str(rec.id),
            "overall_status": run.overall_status,
            "completed_stages_count": run.completed_stages_count,
            "unified_report_id": str(run.unified_report_id) if run.unified_report_id else None,
        },
    )
    return run


def on_stage_job_transition(
    db: Session,
    *,
    recording_id: uuid.UUID,
    stage_name: str,
    job_id: uuid.UUID,
    job_status: str,
    error_message: str | None = None,
    settings: Settings,
) -> None:
    """Reactive hook invoked by Transcription/Diarization/Analysis/PriceVerification workers on job finish."""
    try:
        runs = db.scalars(
            select(AiPipelineRun)
            .options(selectinload(AiPipelineRun.stages), selectinload(AiPipelineRun.audio_recording))
            .where(
                AiPipelineRun.audio_recording_id == recording_id,
                AiPipelineRun.overall_status.in_(("QUEUED", "PROCESSING")),
            )
            .order_by(AiPipelineRun.created_at.desc())
        ).all()
        for run in runs:
            stage = _stage_map(run).get(stage_name)
            if stage is None:
                continue
            stage.related_job_id = str(job_id)
            if job_status == "FAILED":
                stage.status = "FAILED"
                stage.error_message = error_message or f"{stage_name} job failed."
                stage.completed_at = utc_now()
                run.overall_status = "FAILED"
                run.error_stage = stage_name
                run.error_message = stage.error_message
                run.completed_at = utc_now()
                _recompute_run_counts(run)
                emit_admin_notification(
                    db,
                    company_id=run.company_id,
                    audio_recording_id=recording_id,
                    pipeline_run_id=run.id,
                    related_entity_type=stage_name,
                    related_entity_id=str(job_id),
                    event_type="AI_PROCESSING_FAILURE",
                    severity="HIGH",
                    title=f"AI Stage Failed ({stage_name.replace('_', ' ').title()})",
                    message=(stage.error_message or "Stage failed during background processing.")[:240],
                    dedup_key=f"stage_fail:{run.id}:{stage_name}:{job_id}",
                    deep_link_path=f"/ai-insights?recording={recording_id}",
                )
            elif job_status == "COMPLETED":
                advance_pipeline_run(db, pipeline_run_id=run.id, settings=settings)
        db.commit()
    except Exception:
        logger.exception(
            "Failed advancing pipeline after stage transition rec=%s stage=%s job=%s",
            recording_id,
            stage_name,
            job_id,
        )
        db.rollback()


def resume_waiting_pipelines_after_admin_property_confirm(
    db: Session,
    *,
    recording_id: uuid.UUID,
    company_id: uuid.UUID,
    settings: Settings,
) -> None:
    """Resume any NEEDS_ADMIN_INPUT pipeline run once admin confirms the target property unit."""
    waiting_runs = db.scalars(
        select(AiPipelineRun)
        .options(selectinload(AiPipelineRun.stages), selectinload(AiPipelineRun.audio_recording))
        .where(
            AiPipelineRun.audio_recording_id == recording_id,
            AiPipelineRun.company_id == company_id,
            AiPipelineRun.overall_status == "NEEDS_ADMIN_INPUT",
        )
        .order_by(AiPipelineRun.created_at.desc())
    ).all()
    for run in waiting_runs:
        stages = _stage_map(run)
        s6 = stages.get("PROPERTY_MATCHING")
        s7 = stages.get("PRICE_VERIFICATION")
        s8 = stages.get("REPORT_GENERATION")
        if s6:
            s6.status = "PENDING"
            s6.warning_message = None
        if s7:
            s7.status = "PENDING"
            s7.warning_message = None
        if s8:
            s8.status = "PENDING"
        run.overall_status = "PROCESSING"
        advance_pipeline_run(db, pipeline_run_id=run.id, settings=settings)


def recover_and_advance_stalled_pipelines(
    db: Session, *, settings: Settings
) -> int:
    """Recover/advance any active AI pipelines whose current worker job finished while worker restarted."""
    active_runs = db.scalars(
        select(AiPipelineRun)
        .options(selectinload(AiPipelineRun.stages), selectinload(AiPipelineRun.audio_recording))
        .where(AiPipelineRun.overall_status.in_(("QUEUED", "PROCESSING")))
    ).all()
    advanced = 0
    for run in active_runs:
        prev_status = run.overall_status
        prev_stages = {s.stage_name: s.status for s in run.stages}
        advance_pipeline_run(db, pipeline_run_id=run.id, settings=settings)
        new_stages = {s.stage_name: s.status for s in run.stages}
        if run.overall_status != prev_status or new_stages != prev_stages:
            advanced += 1
    if advanced:
        db.commit()
    return advanced


def get_latest_pipeline_for_recording_for_admin(
    db: Session, *, admin_user: User, recording_id: uuid.UUID
) -> AiPipelineRunResponse | None:
    rec = db.scalar(
        select(AudioRecording).where(
            AudioRecording.id == recording_id,
            AudioRecording.company_id == admin_user.company_id,
        )
    )
    if rec is None:
        raise HTTPException(status_code=404, detail="Audio recording not found.")
    run = db.scalar(
        select(AiPipelineRun)
        .options(selectinload(AiPipelineRun.stages), selectinload(AiPipelineRun.audio_recording))
        .where(
            AiPipelineRun.audio_recording_id == recording_id,
            AiPipelineRun.company_id == admin_user.company_id,
        )
        .order_by(AiPipelineRun.created_at.desc())
        .limit(1)
    )
    if run is None:
        return None
    return pipeline_run_to_schema(run, recording_title=rec.title)


def retry_pipeline_stage_for_admin(
    db: Session,
    *,
    admin_user: User,
    pipeline_run_id: uuid.UUID,
    stage_name: str | None,
    settings: Settings,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> AiPipelineRunResponse:
    run = db.scalar(
        select(AiPipelineRun)
        .options(selectinload(AiPipelineRun.stages), selectinload(AiPipelineRun.audio_recording))
        .where(
            AiPipelineRun.id == pipeline_run_id,
            AiPipelineRun.company_id == admin_user.company_id,
        )
    )
    if run is None:
        raise HTTPException(status_code=404, detail="Pipeline run not found.")
    if run.overall_status == "CANCELLED":
        raise HTTPException(status_code=409, detail="Cancelled pipeline cannot be retried; start a new run.")

    target_stage_name = stage_name or run.error_stage
    if not target_stage_name:
        failed_st = next((s for s in run.stages if s.status == "FAILED"), None)
        target_stage_name = failed_st.stage_name if failed_st else "AUDIO_VALIDATION"

    target_stage = _stage_map(run).get(target_stage_name)
    if target_stage is None:
        raise HTTPException(status_code=400, detail=f"Invalid stage name '{target_stage_name}'.")

    # Preserve all earlier completed stages; reset only the target stage and downstream dependents!
    target_order = target_stage.stage_order
    for st in run.stages:
        if st.stage_order >= target_order:
            st.status = "PENDING"
            st.error_message = None
            st.warning_message = None
            st.completed_at = None
            st.started_at = None
            st.duration_seconds = None
            st.related_job_id = None
            st.related_job_type = None
            st.reused_from_cache = False
            if st.stage_order == target_order:
                st.retry_count += 1

    # Mark force_recompute cleanly ONLY when explicitly retrying an already-completed heavy stage
    run.overall_status = "PROCESSING"
    run.error_stage = None
    run.error_message = None
    run.retry_count += 1
    run.completed_at = None

    record_audit_log(
        db,
        action="AI_PIPELINE_STAGE_RETRIED",
        resource_type="AI_PIPELINE_RUN",
        company_id=admin_user.company_id,
        actor_user_id=admin_user.id,
        actor_role="ADMIN",
        resource_id=str(run.id),
        ip_address=ip_address,
        user_agent=user_agent,
        details={"target_stage": target_stage_name, "retry_count": run.retry_count},
    )
    run = advance_pipeline_run(db, pipeline_run_id=run.id, settings=settings)
    db.commit()
    db.refresh(run)
    return pipeline_run_to_schema(run)


def cancel_pipeline_run_for_admin(
    db: Session,
    *,
    admin_user: User,
    pipeline_run_id: uuid.UUID,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> AiPipelineRunResponse:
    run = db.scalar(
        select(AiPipelineRun)
        .options(selectinload(AiPipelineRun.stages), selectinload(AiPipelineRun.audio_recording))
        .where(
            AiPipelineRun.id == pipeline_run_id,
            AiPipelineRun.company_id == admin_user.company_id,
        )
    )
    if run is None:
        raise HTTPException(status_code=404, detail="Pipeline run not found.")
    if run.overall_status in ("COMPLETED", "COMPLETED_WITH_WARNINGS", "CANCELLED"):
        return pipeline_run_to_schema(run)

    for st in run.stages:
        if st.status in ("PENDING", "QUEUED", "NEEDS_ADMIN_INPUT"):
            st.status = "CANCELLED"
            st.completed_at = utc_now()
    # Mark strictly QUEUED stage jobs linked to this run failed/cancelled safely (never interrupting active C++ CPU inference mid-call)
    for model_cls in (TranscriptionJob, SpeakerDiarizationJob, ConversationAnalysisJob):
        queued_jobs = db.scalars(
            select(model_cls).where(
                model_cls.audio_recording_id == run.audio_recording_id,
                model_cls.company_id == admin_user.company_id,
                model_cls.status == "QUEUED",
            )
        ).all()
        for qj in queued_jobs:
            qj.status = "FAILED"
            qj.error_message = "Pipeline cancelled by administrator prior to worker execution."
            qj.completed_at = utc_now()

    run.overall_status = "CANCELLED"
    run.cancelled_at = utc_now()
    run.completed_at = run.cancelled_at
    _recompute_run_counts(run)

    record_audit_log(
        db,
        action="AI_PIPELINE_CANCELLED",
        resource_type="AI_PIPELINE_RUN",
        company_id=admin_user.company_id,
        actor_user_id=admin_user.id,
        actor_role="ADMIN",
        resource_id=str(run.id),
        ip_address=ip_address,
        user_agent=user_agent,
        details={"recording_id": str(run.audio_recording_id)},
    )
    db.commit()
    db.refresh(run)
    return pipeline_run_to_schema(run)
