"""Phase 6.5 Intelligence Overview Analytics, Findings Center, Notifications, Diagnostics & Authorized Ingestion."""

from __future__ import annotations

import logging
import uuid
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.core.config import Settings
from app.core.storage import get_storage_backend
from app.modules.audit.service import record_audit_log
from app.modules.calling.models import BusinessCall
from app.modules.crm.models import Customer
from app.modules.identity.models import User
from app.modules.inventory.models import Project, ProjectWing, PropertyUnit
from app.modules.transcription.audio_pipeline import (
    probe_and_validate_audio,
    sanitize_display_filename,
)
from app.modules.transcription.diarization_engine import (
    resolve_diarization_cache_dir,
)
from app.modules.transcription.intelligence_schemas import (
    AdminNotificationResponse,
    AiSystemStatusResponse,
    AuthorizedRecordingIngestionResponse,
    ChartCountItem,
    ChartDateSeriesPoint,
    CompanyAiPreferencesResponse,
    CompanyAiPreferencesUpdateRequest,
    CustomerConversationInsightItem,
    CustomerInsightsResponse,
    EmployeeCallContextRow,
    EngineAvailabilityStatus,
    PaginatedNotificationsResponse,
    PaginatedUnifiedFindingsResponse,
    ProcessingQueueResponse,
    RecentConversationInsightItem,
    StageDurationStat,
    UnifiedAiReportResponse,
    UnifiedFindingItemResponse,
    UnifiedIntelligenceOverviewResponse,
    WorkerStatusSnapshot,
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
    ExtractedMonetaryStatement,
    PriceVerificationFinding,
    PriceVerificationResult,
    PropertyPriceVerificationJob,
    SpeakerDiarizationJob,
    SpeakerDiarizationResult,
    TranscriptionJob,
    TranscriptionResult,
    UnifiedAiReport,
    utc_now,
)
from app.modules.transcription.ollama_client import LocalOllamaClient
from app.modules.transcription.pipeline_service import (
    build_and_store_unified_report,
    get_or_create_company_preferences,
    notification_to_schema,
    pipeline_run_to_schema,
    report_to_schema,
    start_complete_pipeline_for_recording,
)
from app.modules.transcription.report_pdf import (
    render_report_csv,
    render_report_html,
    render_report_json_bytes,
    render_report_pdf_bytes,
    render_report_txt,
)

logger = logging.getLogger(__name__)


def _prefs_to_schema(p: CompanyAiPreferences) -> CompanyAiPreferencesResponse:
    return CompanyAiPreferencesResponse(
        company_id=p.company_id,
        auto_run_pipeline_on_manual_upload=p.auto_run_pipeline_on_manual_upload,
        auto_run_pipeline_on_authorized_ingestion=p.auto_run_pipeline_on_authorized_ingestion,
        auto_generate_unified_report=p.auto_generate_unified_report,
        auto_notify_on_completion=p.auto_notify_on_completion,
        notify_only_high_priority_findings=p.notify_only_high_priority_findings,
        max_active_pipelines_per_company=p.max_active_pipelines_per_company,
        updated_at=p.updated_at,
    )


def get_company_ai_preferences_for_admin(
    db: Session, *, admin_user: User, settings: Settings
) -> CompanyAiPreferencesResponse:
    prefs = get_or_create_company_preferences(
        db, company_id=admin_user.company_id, settings=settings
    )
    db.commit()
    return _prefs_to_schema(prefs)


def update_company_ai_preferences_for_admin(
    db: Session,
    *,
    admin_user: User,
    payload: CompanyAiPreferencesUpdateRequest,
    settings: Settings,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> CompanyAiPreferencesResponse:
    prefs = get_or_create_company_preferences(
        db, company_id=admin_user.company_id, settings=settings
    )
    changes: dict[str, Any] = {}
    for field in (
        "auto_run_pipeline_on_manual_upload",
        "auto_run_pipeline_on_authorized_ingestion",
        "auto_generate_unified_report",
        "auto_notify_on_completion",
        "notify_only_high_priority_findings",
        "max_active_pipelines_per_company",
    ):
        val = getattr(payload, field)
        if val is not None:
            setattr(prefs, field, val)
            changes[field] = val
    prefs.updated_by_user_id = admin_user.id

    record_audit_log(
        db,
        action="AI_PREFERENCES_UPDATED",
        resource_type="COMPANY_AI_PREFERENCES",
        company_id=admin_user.company_id,
        actor_user_id=admin_user.id,
        actor_role="ADMIN",
        resource_id=str(prefs.id),
        ip_address=ip_address,
        user_agent=user_agent,
        details=changes,
    )
    db.commit()
    db.refresh(prefs)
    return _prefs_to_schema(prefs)


def _in_date_range(
    dt: datetime | None, date_from: datetime | None, date_to: datetime | None
) -> bool:
    if dt is None:
        return date_from is None and date_to is None
    if date_from is not None and dt < date_from:
        return False
    if date_to is not None and dt > date_to:
        return False
    return True


def get_unified_intelligence_overview_for_admin(
    db: Session,
    *,
    admin_user: User,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    employee_id: uuid.UUID | None = None,
    project_id: uuid.UUID | None = None,
) -> UnifiedIntelligenceOverviewResponse:
    """Compute genuine PostgreSQL-derived intelligence metrics and analytics strictly per company."""
    cid = admin_user.company_id

    # If project_id filter is provided, find unit IDs under that project
    project_unit_ids: set[uuid.UUID] | None = None
    if project_id is not None:
        project_unit_ids = set(
            db.scalars(
                select(PropertyUnit.id).where(
                    PropertyUnit.company_id == cid,
                    PropertyUnit.project_id == project_id,
                )
            ).all()
        )

    rec_stmt = (
        select(AudioRecording)
        .options(
            selectinload(AudioRecording.results),
            selectinload(AudioRecording.diarization_results),
            selectinload(AudioRecording.analysis_results).selectinload(
                ConversationAnalysisResult.findings
            ),
            selectinload(AudioRecording.price_verification_results).selectinload(
                PriceVerificationResult.findings
            ),
            selectinload(AudioRecording.price_verification_results).selectinload(
                PriceVerificationResult.property_matches
            ),
            selectinload(AudioRecording.pipeline_runs).selectinload(AiPipelineRun.stages),
            selectinload(AudioRecording.unified_reports),
        )
        .where(
            AudioRecording.company_id == cid,
            AudioRecording.status == "AVAILABLE",
        )
    )
    if employee_id is not None:
        rec_stmt = rec_stmt.where(AudioRecording.employee_id == employee_id)

    all_recs = db.scalars(rec_stmt).unique().all()

    filtered_recs: list[AudioRecording] = []
    for r in all_recs:
        ref_dt = r.recorded_at or r.created_at
        if not _in_date_range(ref_dt, date_from, date_to):
            continue
        if project_unit_ids is not None:
            latest_pv = r.price_verification_results[0] if r.price_verification_results else None
            if latest_pv is None or not any(
                m.property_unit_id in project_unit_ids
                for m in latest_pv.property_matches
            ):
                continue
        filtered_recs.append(r)

    total_rec = len(filtered_recs)
    analyzed_rec = 0
    no_concerns_rec = 0
    requires_review_rec = 0
    awaiting_rec = 0
    processing_rec = 0
    completed_reports = 0
    needs_input_rec = 0
    failed_pipe_rec = 0
    quality_warn_rec = 0

    total_policy = 0
    high_prio_policy = 0
    pending_reviews = 0
    confirmed_policy = 0
    false_pos_policy = 0
    resolved_policy = 0

    price_disc_total = 0
    verified_price_disc = 0
    unverified_price_disc = 0

    category_counts: dict[str, int] = defaultdict(int)
    review_dist: dict[str, int] = defaultdict(int)
    quality_counts: dict[str, int] = defaultdict(int)
    daily_series: dict[str, dict[str, int]] = defaultdict(
        lambda: {
            "recordings_analyzed": 0,
            "conversations_requiring_review": 0,
            "completed_reviews": 0,
            "price_discrepancies": 0,
            "policy_findings": 0,
        }
    )
    emp_stats: dict[uuid.UUID, dict[str, int]] = defaultdict(
        lambda: {"calls": 0, "pending": 0, "confirmed": 0}
    )
    confirmed_vs_dismissed = {"CONFIRMED": 0, "DISMISSED_OR_FP": 0, "PENDING": 0}

    # Resolve names and BusinessCall simulation flags in batch cleanly
    ov_emp_ids = {r.employee_id for r in filtered_recs if r.employee_id is not None}
    ov_cust_ids = {r.customer_id for r in filtered_recs if r.customer_id is not None}
    ov_call_ids = {r.business_call_id for r in filtered_recs if r.business_call_id is not None}

    ov_emp_names = (
        {
            u.id: ((u.profile.full_name if u.profile else None) or u.email)
            for u in db.scalars(
                select(User)
                .options(selectinload(User.profile))
                .where(User.company_id == cid, User.id.in_(ov_emp_ids))
            ).all()
        }
        if ov_emp_ids
        else {}
    )
    ov_cust_names = (
        {
            c.id: c.full_name
            for c in db.scalars(
                select(Customer).where(Customer.company_id == cid, Customer.id.in_(ov_cust_ids))
            ).all()
        }
        if ov_cust_ids
        else {}
    )
    sim_call_flags = (
        dict(
            db.execute(
                select(BusinessCall.id, BusinessCall.is_simulated).where(
                    BusinessCall.company_id == cid, BusinessCall.id.in_(ov_call_ids)
                )
            ).all()
        )
        if ov_call_ids
        else {}
    )

    recent_conv_candidates: list[tuple[datetime, RecentConversationInsightItem]] = []

    for r in filtered_recs:
        latest_run = r.pipeline_runs[0] if r.pipeline_runs else None
        latest_an = r.analysis_results[0] if r.analysis_results else None
        latest_pv = r.price_verification_results[0] if r.price_verification_results else None
        latest_rep = r.unified_reports[0] if r.unified_reports else None

        if r.employee_id is not None:
            emp_stats[r.employee_id]["calls"] += 1

        if latest_rep is not None:
            completed_reports += 1

        has_ambiguous_prop = bool(
            latest_pv is not None
            and latest_pv.overall_outcome == "AMBIGUOUS_PROPERTY"
            and any(
                m.match_status in ("MULTIPLE_CANDIDATES", "NO_MATCH", "INSUFFICIENT_INFORMATION")
                and not m.is_admin_confirmed
                for m in latest_pv.property_matches
            )
        )

        if latest_run is not None:
            if latest_run.overall_status in ("QUEUED", "PROCESSING"):
                processing_rec += 1
            elif latest_run.overall_status == "NEEDS_ADMIN_INPUT":
                needs_input_rec += 1
            elif latest_run.overall_status == "FAILED":
                failed_pipe_rec += 1
        elif has_ambiguous_prop:
            needs_input_rec += 1

        conv_has_pending_review = False
        conv_has_high_prio_pending = False
        conv_has_any_concern = False

        if latest_an is not None:
            analyzed_rec += 1
            day_key = (r.recorded_at or latest_an.created_at).strftime("%Y-%m-%d")
            daily_series[day_key]["recordings_analyzed"] += 1
            if latest_an.quality_warnings_json or latest_an.analysis_status == "INSUFFICIENT_EVIDENCE":
                quality_warn_rec += 1
                conv_has_pending_review = True
                for w in latest_an.quality_warnings_json or []:
                    code = str(w.get("code") or "QUALITY_WARNING")
                    quality_counts[code] += 1
                if latest_an.analysis_status == "INSUFFICIENT_EVIDENCE" and not (latest_an.quality_warnings_json or []):
                    quality_counts["INSUFFICIENT_EVIDENCE"] += 1

            for f in latest_an.findings:
                total_policy += 1
                conv_has_any_concern = True
                daily_series[day_key]["policy_findings"] += 1
                category_counts[f.category] += 1
                review_dist[f.review_status] += 1
                if f.review_priority == "HIGH":
                    high_prio_policy += 1
                if f.review_status == "PENDING_REVIEW":
                    pending_reviews += 1
                    conv_has_pending_review = True
                    if f.review_priority == "HIGH":
                        conv_has_high_prio_pending = True
                    confirmed_vs_dismissed["PENDING"] += 1
                    if r.employee_id:
                        emp_stats[r.employee_id]["pending"] += 1
                elif f.review_status in ("CONFIRMED_POLICY_CONCERN", "CONFIRMED", "ESCALATED"):
                    confirmed_policy += 1
                    confirmed_vs_dismissed["CONFIRMED"] += 1
                    if f.reviewed_at:
                        rev_day = f.reviewed_at.strftime("%Y-%m-%d")
                        daily_series[rev_day]["completed_reviews"] += 1
                    if r.employee_id:
                        emp_stats[r.employee_id]["confirmed"] += 1
                elif f.review_status == "FALSE_POSITIVE":
                    false_pos_policy += 1
                    confirmed_vs_dismissed["DISMISSED_OR_FP"] += 1
                    if f.reviewed_at:
                        rev_day = f.reviewed_at.strftime("%Y-%m-%d")
                        daily_series[rev_day]["completed_reviews"] += 1
                elif f.review_status in ("RESOLVED", "INSUFFICIENT_EVIDENCE", "NOT_CONCERNING"):
                    resolved_policy += 1
                    confirmed_vs_dismissed["DISMISSED_OR_FP"] += 1
                    if f.reviewed_at:
                        rev_day = f.reviewed_at.strftime("%Y-%m-%d")
                        daily_series[rev_day]["completed_reviews"] += 1
        else:
            if not (latest_run and latest_run.overall_status in ("QUEUED", "PROCESSING")):
                awaiting_rec += 1

        pv_has_disc = False
        if latest_pv is not None:
            p_day = (r.recorded_at or latest_pv.created_at).strftime("%Y-%m-%d")
            seen_pv_keys: set[tuple[Any, ...]] = set()
            for pf in latest_pv.findings:
                dedup_k = (pf.property_unit_id, pf.outcome, pf.quoted_amount)
                if dedup_k in seen_pv_keys:
                    continue
                seen_pv_keys.add(dedup_k)
                if pf.outcome in (
                    "POTENTIAL_OVERQUOTE",
                    "POTENTIAL_UNAUTHORIZED_DISCOUNT",
                    "UNVERIFIED_ADDITIONAL_CHARGE",
                ):
                    pv_has_disc = True
                    conv_has_any_concern = True
                    price_disc_total += 1
                    daily_series[p_day]["price_discrepancies"] += 1
                    category_counts["POTENTIAL_PRICE_DISCREPANCY"] += 1
                    review_dist[pf.review_status] += 1
                    if pf.review_status == "PENDING_REVIEW":
                        pending_reviews += 1
                        conv_has_pending_review = True
                        if pf.review_priority == "HIGH":
                            conv_has_high_prio_pending = True
                        unverified_price_disc += 1
                        confirmed_vs_dismissed["PENDING"] += 1
                    elif pf.review_status == "CONFIRMED_PRICE_DISCREPANCY":
                        verified_price_disc += 1
                        confirmed_vs_dismissed["CONFIRMED"] += 1
                        if pf.reviewed_at:
                            rev_day = pf.reviewed_at.strftime("%Y-%m-%d")
                            daily_series[rev_day]["completed_reviews"] += 1
                    elif pf.review_status in (
                        "FALSE_POSITIVE",
                        "AUTHORIZED_DIFFERENCE",
                        "INSUFFICIENT_EVIDENCE",
                        "RESOLVED",
                    ):
                        confirmed_vs_dismissed["DISMISSED_OR_FP"] += 1
                        if pf.reviewed_at:
                            rev_day = pf.reviewed_at.strftime("%Y-%m-%d")
                            daily_series[rev_day]["completed_reviews"] += 1
                elif pf.outcome in (
                    "AMBIGUOUS_PROPERTY",
                    "NEEDS_ADMIN_VERIFICATION",
                    "HISTORICAL_PRICE_UNAVAILABLE",
                ):
                    conv_has_pending_review = True

        # Strict classification of No Concerns vs Requires Review
        is_processing_or_failed = (
            latest_run is not None
            and latest_run.overall_status in ("QUEUED", "PROCESSING", "FAILED", "CANCELLED")
        )
        is_needs_input = (
            (latest_run is not None and latest_run.overall_status == "NEEDS_ADMIN_INPUT")
            or has_ambiguous_prop
        )
        if conv_has_pending_review or is_needs_input:
            requires_review_rec += 1
            if latest_an is not None:
                day_key = (r.recorded_at or latest_an.created_at).strftime("%Y-%m-%d")
                daily_series[day_key]["conversations_requiring_review"] += 1

        is_strictly_clean = (
            latest_an is not None
            and latest_an.analysis_status == "COMPLETED"
            and len(latest_an.findings) == 0
            and not bool(latest_an.quality_warnings_json)
            and not is_processing_or_failed
            and not is_needs_input
            and not pv_has_disc
            and not conv_has_pending_review
            and (
                latest_pv is None
                or latest_pv.overall_outcome
                in ("PRICE_MATCHED", "NON_COMPARABLE_AMOUNTS", "INSUFFICIENT_PRICE_EVIDENCE")
            )
        )
        if is_strictly_clean:
            no_concerns_rec += 1

        # Build recent conversation insights summary
        if latest_run and latest_run.overall_status in ("QUEUED", "PROCESSING"):
            biz_status = "ANALYZING"
        elif latest_run and latest_run.overall_status == "FAILED":
            biz_status = "ANALYSIS_FAILED"
        elif is_needs_input:
            biz_status = "INFORMATION_REQUIRED"
        elif latest_an is None:
            biz_status = "AWAITING_ANALYSIS"
        elif conv_has_high_prio_pending:
            biz_status = "HIGH_PRIORITY_CONCERN"
        elif conv_has_pending_review:
            biz_status = "REQUIRES_REVIEW"
        elif conv_has_any_concern:
            biz_status = "REVIEWED"
        elif is_strictly_clean:
            biz_status = "NO_CONCERNS_DETECTED"
        else:
            biz_status = "REQUIRES_REVIEW"

        pending_cnt_for_conv = 0
        if latest_an:
            pending_cnt_for_conv += sum(
                1 for f in latest_an.findings if f.review_status == "PENDING_REVIEW"
            )
        if latest_pv:
            pending_cnt_for_conv += sum(
                1
                for pf in latest_pv.findings
                if pf.review_status == "PENDING_REVIEW"
                and pf.outcome
                in (
                    "POTENTIAL_OVERQUOTE",
                    "POTENTIAL_UNAUTHORIZED_DISCOUNT",
                    "UNVERIFIED_ADDITIONAL_CHARGE",
                )
            )
        ref_dt = r.recorded_at or r.created_at
        recent_conv_candidates.append(
            (
                ref_dt,
                RecentConversationInsightItem(
                    recording_id=r.id,
                    business_call_id=r.business_call_id,
                    source_type=r.source_type,
                    is_simulated_call=bool(
                        sim_call_flags.get(r.business_call_id, False)
                    )
                    if r.business_call_id
                    else False,
                    title=r.title,
                    customer_id=r.customer_id,
                    customer_name=ov_cust_names.get(r.customer_id)
                    if r.customer_id
                    else None,
                    employee_id=r.employee_id,
                    employee_name=ov_emp_names.get(r.employee_id)
                    if r.employee_id
                    else None,
                    duration_seconds=r.duration_seconds,
                    recorded_at=ref_dt,
                    short_summary=(latest_an.conversation_overview[:220].strip() if latest_an and latest_an.conversation_overview else None),
                    business_status=biz_status,
                    pending_findings_count=pending_cnt_for_conv,
                ),
            )
        )

    # Stage job counts & average stage durations from PostgreSQL
    completed_jobs = 0
    failed_jobs = 0
    for jcls in (TranscriptionJob, SpeakerDiarizationJob, ConversationAnalysisJob, PropertyPriceVerificationJob):
        completed_jobs += int(
            db.scalar(
                select(func.count(jcls.id)).where(
                    jcls.company_id == cid, jcls.status == "COMPLETED"
                )
            )
            or 0
        )
        failed_jobs += int(
            db.scalar(
                select(func.count(jcls.id)).where(
                    jcls.company_id == cid, jcls.status == "FAILED"
                )
            )
            or 0
        )

    stage_dur_rows = db.execute(
        select(
            AiPipelineStage.stage_name,
            func.avg(AiPipelineStage.duration_seconds),
            func.count(AiPipelineStage.id),
        )
        .where(
            AiPipelineStage.company_id == cid,
            AiPipelineStage.duration_seconds.is_not(None),
            AiPipelineStage.reused_from_cache.is_(False),
        )
        .group_by(AiPipelineStage.stage_name)
    ).all()
    avg_stage_stats = [
        StageDurationStat(
            stage_name=str(name),
            average_duration_seconds=round(float(avg_s or 0.0), 2),
            sample_count=int(cnt or 0),
        )
        for name, avg_s, cnt in stage_dur_rows
    ]

    unread_notes = int(
        db.scalar(
            select(func.count(AdminNotification.id)).where(
                AdminNotification.company_id == cid,
                AdminNotification.is_read.is_(False),
            )
        )
        or 0
    )

    # Employee context rows with factual names (zero dishonesty scores)
    emp_rows: list[EmployeeCallContextRow] = []
    if emp_stats:
        users = db.scalars(
            select(User)
            .options(selectinload(User.profile))
            .where(User.company_id == cid, User.id.in_(list(emp_stats.keys())))
        ).all()
        user_name_by_id = {
            u.id: ((u.profile.full_name if u.profile else None) or u.email) for u in users
        }
        for eid, st in emp_stats.items():
            emp_rows.append(
                EmployeeCallContextRow(
                    employee_id=eid,
                    employee_name=user_name_by_id.get(eid, "Employee"),
                    recorded_calls_count=st["calls"],
                    pending_review_findings_count=st["pending"],
                    confirmed_findings_count=st["confirmed"],
                )
            )
        emp_rows.sort(key=lambda x: x.recorded_calls_count, reverse=True)

    recent_conv_candidates.sort(key=lambda x: x[0], reverse=True)

    return UnifiedIntelligenceOverviewResponse(
        total_authorized_recordings=total_rec,
        analyzed_recordings=analyzed_rec,
        no_concerns_detected_conversations=no_concerns_rec,
        conversations_requiring_review=requires_review_rec,
        awaiting_analysis_recordings=awaiting_rec,
        currently_processing_recordings=processing_rec,
        completed_ai_reports=completed_reports,
        needs_admin_input_recordings=needs_input_rec,
        failed_pipeline_recordings=failed_pipe_rec,
        quality_warning_recordings=quality_warn_rec,
        total_policy_concerns=total_policy,
        high_priority_findings=high_prio_policy,
        pending_reviews=pending_reviews,
        confirmed_policy_concerns=confirmed_policy,
        false_positive_findings=false_pos_policy,
        resolved_findings=resolved_policy,
        price_discrepancy_count=price_disc_total,
        verified_price_discrepancies=verified_price_disc,
        unverified_price_discrepancies=unverified_price_disc,
        completed_stage_jobs=completed_jobs,
        failed_stage_jobs=failed_jobs,
        unread_notifications_count=unread_notes,
        analysis_volume_series=[
            ChartDateSeriesPoint(date=dt, **vals)
            for dt, vals in sorted(daily_series.items())
        ],
        findings_by_category=[
            ChartCountItem(label=k.replace("_", " ").title(), count=v, key=k)
            for k, v in sorted(category_counts.items(), key=lambda x: x[1], reverse=True)
        ],
        review_status_distribution=[
            ChartCountItem(label=k.replace("_", " ").title(), count=v, key=k)
            for k, v in sorted(review_dist.items(), key=lambda x: x[1], reverse=True)
        ],
        confirmed_vs_dismissed=[
            ChartCountItem(label="Confirmed", count=confirmed_vs_dismissed["CONFIRMED"], key="CONFIRMED"),
            ChartCountItem(label="Dismissed / False Positive", count=confirmed_vs_dismissed["DISMISSED_OR_FP"], key="DISMISSED_OR_FP"),
            ChartCountItem(label="Pending Review", count=confirmed_vs_dismissed["PENDING"], key="PENDING"),
        ],
        avg_duration_by_stage=avg_stage_stats,
        quality_issues_breakdown=[
            ChartCountItem(label=k.replace("_", " ").title(), count=v, key=k)
            for k, v in sorted(quality_counts.items(), key=lambda x: x[1], reverse=True)
        ],
        employee_context_counts=emp_rows,
        recent_conversation_insights=[item for _, item in recent_conv_candidates[:12]],
    )


def get_processing_queue_for_admin(
    db: Session, *, admin_user: User
) -> ProcessingQueueResponse:
    cid = admin_user.company_id
    runs = (
        db.scalars(
            select(AiPipelineRun)
            .options(selectinload(AiPipelineRun.stages), selectinload(AiPipelineRun.audio_recording))
            .where(AiPipelineRun.company_id == cid)
            .order_by(AiPipelineRun.created_at.desc())
            .limit(40)
        )
        .unique()
        .all()
    )
    active_runs = [
        pipeline_run_to_schema(r)
        for r in runs
        if r.overall_status in ("QUEUED", "PROCESSING", "NEEDS_ADMIN_INPUT")
    ]
    recent_runs = [
        pipeline_run_to_schema(r)
        for r in runs
        if r.overall_status not in ("QUEUED", "PROCESSING", "NEEDS_ADMIN_INPUT")
    ][:20]

    queued_cnt = 0
    proc_cnt = 0
    fail_cnt = 0
    for jcls in (TranscriptionJob, SpeakerDiarizationJob, ConversationAnalysisJob, PropertyPriceVerificationJob):
        queued_cnt += int(db.scalar(select(func.count(jcls.id)).where(jcls.company_id == cid, jcls.status == "QUEUED")) or 0)
        proc_cnt += int(db.scalar(select(func.count(jcls.id)).where(jcls.company_id == cid, jcls.status == "PROCESSING")) or 0)
        fail_cnt += int(db.scalar(select(func.count(jcls.id)).where(jcls.company_id == cid, jcls.status == "FAILED")) or 0)

    return ProcessingQueueResponse(
        active_runs=active_runs,
        recent_runs=recent_runs,
        queued_stage_jobs_count=queued_cnt,
        processing_stage_jobs_count=proc_cnt,
        failed_stage_jobs_count=fail_cnt,
    )


def list_unified_findings_for_admin(
    db: Session,
    *,
    admin_user: User,
    source_kind: str | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    recording_id: uuid.UUID | None = None,
    customer_id: uuid.UUID | None = None,
    employee_id: uuid.UUID | None = None,
    project_id: uuid.UUID | None = None,
    property_unit_id: uuid.UUID | None = None,
    category: str | None = None,
    priority: str | None = None,
    review_status: str | None = None,
    search: str | None = None,
    page: int = 1,
    page_size: int = 25,
) -> PaginatedUnifiedFindingsResponse:
    """Aggregate Policy Concerns, Price Discrepancies, Transcript Quality Warnings, and Additional Participant Indicators cleanly."""
    cid = admin_user.company_id
    rec_stmt = (
        select(AudioRecording)
        .options(
            selectinload(AudioRecording.diarization_results),
            selectinload(AudioRecording.analysis_results).selectinload(
                ConversationAnalysisResult.findings
            ),
            selectinload(AudioRecording.price_verification_results).selectinload(
                PriceVerificationResult.findings
            ),
            selectinload(AudioRecording.price_verification_results).selectinload(
                PriceVerificationResult.property_matches
            ),
        )
        .where(
            AudioRecording.company_id == cid,
            AudioRecording.status == "AVAILABLE",
        )
    )
    if recording_id is not None:
        rec_stmt = rec_stmt.where(AudioRecording.id == recording_id)
    if customer_id is not None:
        rec_stmt = rec_stmt.where(AudioRecording.customer_id == customer_id)
    if employee_id is not None:
        rec_stmt = rec_stmt.where(AudioRecording.employee_id == employee_id)

    recs = db.scalars(rec_stmt).unique().all()

    user_ids = {r.employee_id for r in recs if r.employee_id is not None}
    cust_ids = {r.customer_id for r in recs if r.customer_id is not None}
    user_names = (
        {
            u.id: ((u.profile.full_name if u.profile else None) or u.email)
            for u in db.scalars(
                select(User)
                .options(selectinload(User.profile))
                .where(User.company_id == cid, User.id.in_(user_ids))
            ).all()
        }
        if user_ids
        else {}
    )
    cust_names = (
        {
            c.id: c.full_name
            for c in db.scalars(
                select(Customer).where(Customer.company_id == cid, Customer.id.in_(cust_ids))
            ).all()
        }
        if cust_ids
        else {}
    )

    unit_rows = db.execute(
        select(PropertyUnit, Project, ProjectWing)
        .join(Project, Project.id == PropertyUnit.project_id)
        .join(ProjectWing, ProjectWing.id == PropertyUnit.wing_id)
        .where(PropertyUnit.company_id == cid)
    ).all()
    unit_info_map: dict[uuid.UUID, tuple[uuid.UUID, str, str]] = {
        u.id: (p.id, p.name, f"{p.name} · {w.code} · {u.unit_number} ({u.property_type})")
        for u, p, w in unit_rows
    }

    items: list[UnifiedFindingItemResponse] = []
    q = (search or "").strip().lower()

    for r in recs:
        ref_dt = r.recorded_at or r.created_at
        if not _in_date_range(ref_dt, date_from, date_to):
            continue

        c_name = cust_names.get(r.customer_id) if r.customer_id else None
        e_name = user_names.get(r.employee_id) if r.employee_id else None
        latest_diar = r.diarization_results[0] if r.diarization_results else None
        latest_an = r.analysis_results[0] if r.analysis_results else None
        latest_pv = r.price_verification_results[0] if r.price_verification_results else None

        # Resolve primary matched property info if available for recording-level context
        rec_proj_id: uuid.UUID | None = None
        rec_proj_name: str | None = None
        rec_unit_id: uuid.UUID | None = None
        rec_unit_label: str | None = None
        if latest_pv and latest_pv.property_matches:
            for pm in latest_pv.property_matches:
                if pm.property_unit_id and pm.property_unit_id in unit_info_map:
                    rec_unit_id = pm.property_unit_id
                    rec_proj_id, rec_proj_name, rec_unit_label = unit_info_map[pm.property_unit_id]
                    break

        if latest_an is not None:
            for f in latest_an.findings:
                items.append(
                    UnifiedFindingItemResponse(
                        finding_uid=f"an:{f.id}",
                        source_kind="ANALYSIS_CONCERN",
                        is_informational_indicator=False,
                        recording_id=r.id,
                        business_call_id=r.business_call_id,
                        recording_title=r.title,
                        recording_source_type=r.source_type,
                        recorded_at=r.recorded_at,
                        customer_id=r.customer_id,
                        customer_name=c_name,
                        employee_id=r.employee_id,
                        employee_name=e_name,
                        project_id=rec_proj_id,
                        project_name=rec_proj_name,
                        property_unit_id=rec_unit_id,
                        property_unit_label=rec_unit_label,
                        entity_id=f.id,
                        category=f.category,
                        review_priority=f.review_priority,
                        review_status=f.review_status,
                        exact_quote=f.exact_quote,
                        explanation=f.reason,
                        surrounding_context=f.surrounding_context,
                        alternative_interpretation=f.alternative_interpretation,
                        recommended_action=f.recommended_action,
                        speaker_label=f.speaker_label,
                        verified_speaker_role=f.verified_speaker_role,
                        speaker_attribution_status="ASSIGNED" if f.verified_speaker_role else "UNASSIGNED",
                        start_seconds=f.start_seconds,
                        end_seconds=f.end_seconds,
                        admin_review_notes=f.admin_review_notes,
                        reviewed_by_user_id=f.reviewed_by_user_id,
                        reviewed_at=f.reviewed_at,
                        created_at=f.created_at,
                    )
                )

            # Informational quality warnings (strictly marked is_informational_indicator=True!)
            for widx, warn in enumerate(latest_an.quality_warnings_json or []):
                items.append(
                    UnifiedFindingItemResponse(
                        finding_uid=f"qual:{latest_an.id}:{widx}",
                        source_kind="TRANSCRIPT_QUALITY",
                        is_informational_indicator=True,
                        recording_id=r.id,
                        business_call_id=r.business_call_id,
                        recording_title=r.title,
                        recording_source_type=r.source_type,
                        recorded_at=r.recorded_at,
                        customer_id=r.customer_id,
                        customer_name=c_name,
                        employee_id=r.employee_id,
                        employee_name=e_name,
                        project_id=rec_proj_id,
                        project_name=rec_proj_name,
                        property_unit_id=rec_unit_id,
                        property_unit_label=rec_unit_label,
                        entity_id=latest_an.id,
                        category=str(warn.get("code") or "TRANSCRIPT_QUALITY_WARNING"),
                        review_priority="MEDIUM" if str(warn.get("severity")).upper() in ("HIGH", "ERROR") else "LOW",
                        review_status="INFORMATIONAL",
                        exact_quote=warn.get("excerpt"),
                        explanation=str(warn.get("message") or "Transcript quality indicator."),
                        start_seconds=0.0,
                        end_seconds=r.duration_seconds,
                        created_at=latest_an.created_at,
                    )
                )

        if latest_diar is not None and latest_diar.possible_additional_speaker:
            items.append(
                UnifiedFindingItemResponse(
                    finding_uid=f"spk:{latest_diar.id}",
                    source_kind="ADDITIONAL_PARTICIPANT",
                    is_informational_indicator=True,
                    recording_id=r.id,
                    business_call_id=r.business_call_id,
                    recording_title=r.title,
                    recording_source_type=r.source_type,
                    recorded_at=r.recorded_at,
                    customer_id=r.customer_id,
                    customer_name=c_name,
                    employee_id=r.employee_id,
                    employee_name=e_name,
                    project_id=rec_proj_id,
                    project_name=rec_proj_name,
                    property_unit_id=rec_unit_id,
                    property_unit_label=rec_unit_label,
                    entity_id=latest_diar.id,
                    category="ADDITIONAL_SPEAKER_DETECTED",
                    review_priority="LOW",
                    review_status="INFORMATIONAL",
                    explanation=(
                        f"Detected {latest_diar.detected_speaker_count} speaker voices in this recording (>2). "
                        "This is informational only — confirm speaker roles before assuming misconduct."
                    ),
                    start_seconds=0.0,
                    end_seconds=r.duration_seconds,
                    created_at=latest_diar.created_at,
                )
            )

        if latest_pv is not None:
            seen_pv_keys: set[tuple[Any, ...]] = set()
            for pf in latest_pv.findings:
                dedup_k = (pf.property_unit_id, pf.outcome, pf.quoted_amount)
                if dedup_k in seen_pv_keys:
                    continue
                seen_pv_keys.add(dedup_k)
                u_info = unit_info_map.get(pf.property_unit_id) if pf.property_unit_id else None
                f_proj_name = u_info[1] if u_info else rec_proj_name
                f_unit_lbl = u_info[2] if u_info else rec_unit_label
                f_proj_id = u_info[0] if u_info else rec_proj_id
                f_unit_id = pf.property_unit_id or rec_unit_id
                if project_id is not None and f_proj_id != project_id:
                    continue
                if property_unit_id is not None and f_unit_id != property_unit_id:
                    continue
                items.append(
                    UnifiedFindingItemResponse(
                        finding_uid=f"pv:{pf.id}",
                        source_kind="PRICE_DISCREPANCY",
                        is_informational_indicator=(pf.outcome == "PRICE_MATCHED"),
                        recording_id=r.id,
                        business_call_id=r.business_call_id,
                        recording_title=r.title,
                        recording_source_type=r.source_type,
                        recorded_at=r.recorded_at,
                        customer_id=r.customer_id,
                        customer_name=c_name,
                        employee_id=r.employee_id,
                        employee_name=e_name,
                        project_id=f_proj_id,
                        project_name=f_proj_name,
                        property_unit_id=f_unit_id,
                        property_unit_label=f_unit_lbl,
                        entity_id=pf.id,
                        category=pf.outcome,
                        review_priority=pf.review_priority,
                        review_status=pf.review_status,
                        exact_quote=pf.exact_quote,
                        explanation=pf.explanation,
                        speaker_label=pf.speaker_label,
                        verified_speaker_role=pf.verified_speaker_role,
                        speaker_attribution_status="ASSIGNED" if pf.verified_speaker_role else "UNASSIGNED",
                        start_seconds=pf.start_seconds,
                        end_seconds=pf.end_seconds,
                        approved_base_price_inr=str(pf.approved_base_price) if pf.approved_base_price is not None else None,
                        verified_charges_inr=str(pf.verified_additional_charges) if pf.verified_additional_charges is not None else None,
                        verified_taxes_inr=str(pf.verified_applicable_taxes) if pf.verified_applicable_taxes is not None else None,
                        authorized_discount_inr=str(pf.verified_authorized_discount) if pf.verified_authorized_discount is not None else None,
                        quoted_amount_inr=str(pf.quoted_amount) if pf.quoted_amount is not None else None,
                        expected_amount_inr=str(pf.expected_deal_value) if pf.expected_deal_value is not None else None,
                        unexplained_difference_inr=str(pf.unexplained_difference) if pf.unexplained_difference is not None else None,
                        variance_percentage=str(pf.variance_percentage) if pf.variance_percentage is not None else None,
                        pricing_version_used=pf.pricing_version_used,
                        pricing_effective_at=pf.pricing_effective_at,
                        admin_review_notes=pf.admin_review_notes,
                        reviewed_by_user_id=pf.reviewed_by_user_id,
                        reviewed_at=pf.reviewed_at,
                        created_at=pf.created_at,
                    )
                )

    # Apply project/unit filter for non-PV items + remaining attribute filters
    filtered: list[UnifiedFindingItemResponse] = []
    for it in items:
        if source_kind and it.source_kind != source_kind:
            continue
        if category and it.category != category:
            continue
        if priority and it.review_priority != priority:
            continue
        if review_status and it.review_status != review_status:
            continue
        if q:
            hay = " ".join(
                filter(
                    None,
                    [
                        it.recording_title,
                        it.category,
                        it.exact_quote,
                        it.explanation,
                        it.customer_name,
                        it.employee_name,
                        it.property_unit_label,
                    ],
                )
            ).lower()
            if q not in hay:
                continue
        filtered.append(it)

    prio_rank = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}
    filtered.sort(
        key=lambda it: (
            1 if it.is_informational_indicator else 0,
            0 if it.review_status == "PENDING_REVIEW" else 1,
            prio_rank.get(it.review_priority, 3),
            -it.created_at.timestamp(),
        )
    )

    total = len(filtered)
    start = max(0, (page - 1) * page_size)
    sliced = filtered[start : start + page_size]
    return PaginatedUnifiedFindingsResponse(
        items=sliced, total=total, page=page, page_size=page_size
    )


def list_notifications_for_admin(
    db: Session,
    *,
    admin_user: User,
    unread_only: bool = False,
    limit: int = 50,
) -> PaginatedNotificationsResponse:
    cid = admin_user.company_id
    stmt = select(AdminNotification).where(AdminNotification.company_id == cid)
    if unread_only:
        stmt = stmt.where(AdminNotification.is_read.is_(False))
    rows = db.scalars(
        stmt.order_by(AdminNotification.created_at.desc()).limit(max(1, min(limit, 200)))
    ).all()
    total = int(
        db.scalar(
            select(func.count(AdminNotification.id)).where(AdminNotification.company_id == cid)
        )
        or 0
    )
    unread = int(
        db.scalar(
            select(func.count(AdminNotification.id)).where(
                AdminNotification.company_id == cid,
                AdminNotification.is_read.is_(False),
            )
        )
        or 0
    )
    return PaginatedNotificationsResponse(
        items=[notification_to_schema(r) for r in rows],
        total=total,
        unread_count=unread,
    )


def mark_notification_read_for_admin(
    db: Session, *, admin_user: User, notification_id: uuid.UUID
) -> AdminNotificationResponse:
    note = db.scalar(
        select(AdminNotification).where(
            AdminNotification.id == notification_id,
            AdminNotification.company_id == admin_user.company_id,
        )
    )
    if note is None:
        raise HTTPException(status_code=404, detail="Notification not found.")
    if not note.is_read:
        note.is_read = True
        note.read_by_user_id = admin_user.id
        note.read_at = utc_now()
        db.commit()
        db.refresh(note)
    return notification_to_schema(note)


def mark_all_notifications_read_for_admin(
    db: Session, *, admin_user: User
) -> int:
    unread_rows = db.scalars(
        select(AdminNotification).where(
            AdminNotification.company_id == admin_user.company_id,
            AdminNotification.is_read.is_(False),
        )
    ).all()
    now = utc_now()
    for r in unread_rows:
        r.is_read = True
        r.read_by_user_id = admin_user.id
        r.read_at = now
    db.commit()
    return len(unread_rows)


def _worker_snapshot(
    db: Session, *, company_id: uuid.UUID, label: str, job_cls: Any
) -> WorkerStatusSnapshot:
    queued = int(db.scalar(select(func.count(job_cls.id)).where(job_cls.company_id == company_id, job_cls.status == "QUEUED")) or 0)
    processing = int(db.scalar(select(func.count(job_cls.id)).where(job_cls.company_id == company_id, job_cls.status == "PROCESSING")) or 0)
    failed = int(db.scalar(select(func.count(job_cls.id)).where(job_cls.company_id == company_id, job_cls.status == "FAILED")) or 0)
    last_hb = db.scalar(
        select(func.max(job_cls.heartbeat_at)).where(job_cls.company_id == company_id)
    )
    now = utc_now()
    if processing > 0:
        w_status = "ACTIVE"
    elif last_hb is not None and (now - last_hb) <= timedelta(hours=24):
        w_status = "RECENT"
    elif queued > 0 and (last_hb is None or (now - last_hb) > timedelta(minutes=5)):
        w_status = "STALE_OR_OFFLINE"
    else:
        w_status = "IDLE"
    return WorkerStatusSnapshot(
        worker_kind=label,
        status=w_status,  # type: ignore[arg-type]
        last_heartbeat_at=last_hb,
        queued_count=queued,
        processing_count=processing,
        failed_count=fail_safe_int(failed),
    )


def fail_safe_int(val: Any) -> int:
    try:
        return int(val or 0)
    except Exception:
        return 0


def get_ai_system_status_for_admin(
    db: Session, *, admin_user: User, settings: Settings
) -> AiSystemStatusResponse:
    """Inspect real availability of Faster-Whisper, Pyannote, Ollama/Qwen3, and worker queues without leaking secrets."""
    cid = admin_user.company_id

    # 1. Whisper availability check (package + local cache presence)
    whisper_avail = False
    whisper_detail = "faster_whisper disabled."
    if settings.ai_transcription_enabled:
        try:
            import faster_whisper  # type: ignore # noqa: F401
            cache_dir = Path(settings.whisper_model_cache_dir)
            has_cache = cache_dir.exists() and any(cache_dir.iterdir())
            whisper_avail = True
            whisper_detail = (
                "Local model cache ready." if has_cache else "faster_whisper package loaded (cache initializes on first job)."
            )
        except Exception as exc:
            whisper_avail = False
            whisper_detail = f"Unavailable ({exc.__class__.__name__})."

    # 2. Pyannote availability check (NEVER expose HF_TOKEN value!)
    pyannote_avail = False
    pyannote_detail = "Speaker diarization disabled."
    if settings.diarization_enabled:
        try:
            import pyannote.audio  # type: ignore # noqa: F401
            dcache = resolve_diarization_cache_dir(settings)
            has_local_weights = dcache.exists() and any(dcache.iterdir())
            has_hf_configured = bool(settings.hf_token and not settings.hf_token.startswith("hf_replace"))
            pyannote_avail = has_local_weights or has_hf_configured
            if has_local_weights:
                pyannote_detail = "Local Pyannote model cache ready (offline capable)."
            elif has_hf_configured:
                pyannote_detail = "Pyannote package ready (model credentials configured)."
            else:
                pyannote_detail = "Local Pyannote model weights not cached yet."
        except Exception as exc:
            pyannote_avail = False
            pyannote_detail = f"Unavailable ({exc.__class__.__name__})."

    # 3. Ollama + Qwen3 live loopback check
    ollama_health = LocalOllamaClient().check_health(settings)
    ollama_avail = ollama_health.reachable
    qwen_avail = ollama_health.reachable and ollama_health.model_available

    engines = [
        EngineAvailabilityStatus(
            name="Faster-Whisper ASR",
            enabled=settings.ai_transcription_enabled,
            available=whisper_avail,
            model_or_version=f"{settings.whisper_model} ({settings.whisper_device}/{settings.whisper_compute_type})",
            detail=whisper_detail,
        ),
        EngineAvailabilityStatus(
            name="Pyannote Community-1 Diarization",
            enabled=settings.diarization_enabled,
            available=pyannote_avail,
            model_or_version=settings.diarization_model,
            detail=pyannote_detail,
        ),
        EngineAvailabilityStatus(
            name="Local Ollama Loopback Service",
            enabled=settings.ai_analysis_enabled,
            available=ollama_avail,
            model_or_version=settings.ollama_base_url,
            detail="Connected cleanly on loopback." if ollama_avail else (ollama_health.error_message or "Ollama unreachable on loopback."),
        ),
        EngineAvailabilityStatus(
            name="Qwen3 Contextual LLM",
            enabled=settings.ai_analysis_enabled,
            available=qwen_avail,
            model_or_version=f"{settings.ollama_model} (ctx={settings.ollama_context_length})",
            detail="Model loaded/pulled and ready." if qwen_avail else (ollama_health.error_message or f"Model {settings.ollama_model} not found in Ollama."),
        ),
    ]

    workers = [
        _worker_snapshot(db, company_id=cid, label="Transcription Worker", job_cls=TranscriptionJob),
        _worker_snapshot(db, company_id=cid, label="Diarization Worker", job_cls=SpeakerDiarizationJob),
        _worker_snapshot(db, company_id=cid, label="Analysis Worker", job_cls=ConversationAnalysisJob),
        _worker_snapshot(db, company_id=cid, label="Price Verification Worker", job_cls=PropertyPriceVerificationJob),
    ]

    total_q = sum(w.queued_count + w.processing_count for w in workers)
    total_fail = sum(w.failed_count for w in workers)

    last_comp_candidates = [
        db.scalar(
            select(func.max(jcls.completed_at)).where(
                jcls.company_id == cid, jcls.status == "COMPLETED"
            )
        )
        for jcls in (TranscriptionJob, SpeakerDiarizationJob, ConversationAnalysisJob, PropertyPriceVerificationJob)
    ] + [
        db.scalar(
            select(func.max(AiPipelineRun.completed_at)).where(
                AiPipelineRun.company_id == cid,
                AiPipelineRun.overall_status.in_(("COMPLETED", "COMPLETED_WITH_WARNINGS")),
            )
        )
    ]
    valid_dts = [d for d in last_comp_candidates if d is not None]
    last_success = max(valid_dts) if valid_dts else None

    overall = "HEALTHY" if all(e.available or not e.enabled for e in engines) else "DEGRADED"
    prefs = get_or_create_company_preferences(db, company_id=cid, settings=settings)
    db.commit()

    return AiSystemStatusResponse(
        overall_health=overall,  # type: ignore[arg-type]
        engines=engines,
        workers=workers,
        total_queue_length=total_q,
        failed_jobs_total=total_fail,
        last_successful_processing_at=last_success,
        preferences=_prefs_to_schema(prefs),
    )


def get_or_generate_unified_report_for_admin(
    db: Session,
    *,
    admin_user: User,
    recording_id: uuid.UUID,
    regenerate: bool = False,
    settings: Settings,
) -> UnifiedAiReportResponse:
    rec = db.scalar(
        select(AudioRecording).where(
            AudioRecording.id == recording_id,
            AudioRecording.company_id == admin_user.company_id,
        )
    )
    if rec is None:
        raise HTTPException(status_code=404, detail="Audio recording not found.")

    latest_rep = db.scalar(
        select(UnifiedAiReport)
        .where(
            UnifiedAiReport.audio_recording_id == rec.id,
            UnifiedAiReport.company_id == admin_user.company_id,
        )
        .order_by(UnifiedAiReport.created_at.desc())
        .limit(1)
    )
    if latest_rep is not None and not regenerate:
        return report_to_schema(latest_rep)

    latest_run = db.scalar(
        select(AiPipelineRun)
        .where(
            AiPipelineRun.audio_recording_id == rec.id,
            AiPipelineRun.company_id == admin_user.company_id,
        )
        .order_by(AiPipelineRun.created_at.desc())
        .limit(1)
    )
    rep = build_and_store_unified_report(
        db,
        rec=rec,
        pipeline_run=latest_run,
        generated_by_user_id=admin_user.id,
        settings=settings,
    )
    db.commit()
    db.refresh(rep)
    return report_to_schema(rep)


def export_unified_report_for_admin(
    db: Session,
    *,
    admin_user: User,
    recording_id: uuid.UUID,
    export_format: str,
    settings: Settings,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> tuple[bytes, str, str]:
    rep = get_or_generate_unified_report_for_admin(
        db, admin_user=admin_user, recording_id=recording_id, regenerate=False, settings=settings
    )
    fmt = export_format.strip().lower()
    if fmt == "txt":
        body = render_report_txt(rep.payload).encode("utf-8")
        ctype, ext = "text/plain; charset=utf-8", "txt"
    elif fmt == "json":
        body = render_report_json_bytes(rep.payload)
        ctype, ext = "application/json; charset=utf-8", "json"
    elif fmt == "csv":
        body = render_report_csv(rep.payload).encode("utf-8")
        ctype, ext = "text/csv; charset=utf-8", "csv"
    elif fmt == "html":
        body = render_report_html(rep.payload).encode("utf-8")
        ctype, ext = "text/html; charset=utf-8", "html"
    elif fmt == "pdf":
        body = render_report_pdf_bytes(rep.payload)
        ctype, ext = "application/pdf", "pdf"
    else:
        raise HTTPException(
            status_code=400,
            detail="Unsupported report format. Use txt, json, csv, html, or pdf.",
        )

    record_audit_log(
        db,
        action="AI_UNIFIED_REPORT_EXPORTED",
        resource_type="UNIFIED_AI_REPORT",
        company_id=admin_user.company_id,
        actor_user_id=admin_user.id,
        actor_role="ADMIN",
        resource_id=str(rep.id),
        ip_address=ip_address,
        user_agent=user_agent,
        details={"recording_id": str(recording_id), "format": ext},
    )
    db.commit()
    return body, ctype, f"buildguard_ai_report_{recording_id}.{ext}"


def ingest_authorized_business_recording(
    db: Session,
    *,
    admin_user: User,
    settings: Settings,
    file_bytes: bytes,
    original_filename: str | None,
    declared_mime: str | None,
    ingestion_provider: str,
    external_recording_id: str,
    title: str,
    consent_confirmed: bool,
    consent_reference: str | None = None,
    customer_id: uuid.UUID | None = None,
    employee_id: uuid.UUID | None = None,
    business_call_id: uuid.UUID | None = None,
    recorded_at: datetime | None = None,
    expected_sha256: str | None = None,
    start_pipeline: bool | None = None,
    requested_language: str = "auto",
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> AuthorizedRecordingIngestionResponse:
    """Provider-independent ingestion contract for future approved device/carrier business recordings."""
    if not consent_confirmed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Verified customer/employee recording consent is mandatory before ingestion.",
        )

    provider_clean = " ".join((ingestion_provider or "").split()).strip().upper()[:64]
    ext_id_clean = " ".join((external_recording_id or "").split()).strip()[:128]
    if len(provider_clean) < 2 or len(ext_id_clean) < 2:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Valid ingestion_provider and external_recording_id are required.",
        )

    cid = admin_user.company_id

    # Duplicate-ingestion prevention via (company_id, ingestion_provider, external_recording_id)
    existing = db.scalar(
        select(AudioRecording).where(
            AudioRecording.company_id == cid,
            AudioRecording.ingestion_provider == provider_clean,
            AudioRecording.external_recording_id == ext_id_clean,
            AudioRecording.status == "AVAILABLE",
        )
    )
    if existing is not None:
        latest_run = db.scalar(
            select(AiPipelineRun)
            .options(selectinload(AiPipelineRun.stages), selectinload(AiPipelineRun.audio_recording))
            .where(
                AiPipelineRun.audio_recording_id == existing.id,
                AiPipelineRun.company_id == cid,
            )
            .order_by(AiPipelineRun.created_at.desc())
            .limit(1)
        )
        return AuthorizedRecordingIngestionResponse(
            recording_id=existing.id,
            deduplicated=True,
            source_type=existing.source_type,
            ingestion_provider=provider_clean,
            external_recording_id=ext_id_clean,
            pipeline_run=pipeline_run_to_schema(latest_run, recording_title=existing.title)
            if latest_run
            else None,
            message="Recording already ingested cleanly for this provider/external ID; skipped duplicate storage.",
        )

    # Validate linked customer / salesperson / business call + enforce NO synthetic MOCK call ingestion!
    if customer_id is not None:
        if (
            db.scalar(
                select(Customer.id).where(Customer.id == customer_id, Customer.company_id == cid)
            )
            is None
        ):
            raise HTTPException(status_code=404, detail="Customer not found in your company.")
    if employee_id is not None:
        if (
            db.scalar(
                select(User.id).where(User.id == employee_id, User.company_id == cid)
            )
            is None
        ):
            raise HTTPException(status_code=404, detail="Employee not found in your company.")
    if business_call_id is not None:
        bc = db.scalar(
            select(BusinessCall).where(
                BusinessCall.id == business_call_id, BusinessCall.company_id == cid
            )
        )
        if bc is None:
            raise HTTPException(status_code=404, detail="Business call not found in your company.")
        if bc.is_simulated:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Synthetic MOCK calls cannot be ingested via authorized business recording pipeline.",
            )
        customer_id = customer_id or bc.customer_id
        employee_id = employee_id or bc.employee_id
        recorded_at = recorded_at or bc.initiated_at

    max_size_bytes = max(1, settings.max_audio_upload_mb) * 1024 * 1024
    max_duration_seconds = float(max(1, settings.max_audio_duration_minutes) * 60)
    probed = probe_and_validate_audio(
        content=file_bytes,
        original_filename=original_filename,
        declared_mime=declared_mime,
        max_size_bytes=max_size_bytes,
        max_duration_seconds=max_duration_seconds,
    )

    if expected_sha256 and expected_sha256.strip().lower() != probed.sha256_checksum.lower():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded audio SHA-256 checksum failed integrity verification.",
        )

    # Also prevent duplicate SHA-256 on same BusinessCall
    if business_call_id is not None:
        dup_call = db.scalar(
            select(AudioRecording.id).where(
                AudioRecording.company_id == cid,
                AudioRecording.business_call_id == business_call_id,
                AudioRecording.sha256_checksum == probed.sha256_checksum,
                AudioRecording.status == "AVAILABLE",
            )
        )
        if dup_call is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Identical recording audio checksum already exists for this business call.",
            )

    storage = get_storage_backend(settings)
    object_key = storage.save_bytes(
        company_id=cid,
        category="ai_recordings",
        extension=probed.extension,
        content=file_bytes,
    )

    now = utc_now()
    rec = AudioRecording(
        company_id=cid,
        uploaded_by_user_id=admin_user.id,
        customer_id=customer_id,
        employee_id=employee_id,
        business_call_id=business_call_id,
        title=" ".join((title or "").split()).strip()[:200]
        or f"{provider_clean} Recording {ext_id_clean}",
        source_type="AUTHORIZED_DEVICE_RECORDING",
        ingestion_provider=provider_clean,
        external_recording_id=ext_id_clean,
        consent_reference=(consent_reference or "").strip()[:255] or None,
        recorded_at=recorded_at or now,
        consent_confirmed=True,
        consent_confirmed_by_user_id=admin_user.id,
        consent_confirmed_at=now,
        original_filename=sanitize_display_filename(original_filename),
        storage_backend=storage.backend_name,
        object_key=object_key,
        mime_type=probed.mime_type,
        size_bytes=probed.size_bytes,
        sha256_checksum=probed.sha256_checksum,
        duration_seconds=probed.duration_seconds,
        sample_rate=probed.sample_rate,
        channels=probed.channels,
        status="AVAILABLE",
        retention_expires_at=now + timedelta(days=max(1, settings.recording_retention_days)),
    )

    try:
        db.add(rec)
        db.flush()

        record_audit_log(
            db,
            action="AI_AUTHORIZED_RECORDING_INGESTED",
            resource_type="AUDIO_RECORDING",
            company_id=cid,
            actor_user_id=admin_user.id,
            actor_role="ADMIN",
            resource_id=str(rec.id),
            ip_address=ip_address,
            user_agent=user_agent,
            details={
                "source_type": rec.source_type,
                "ingestion_provider": provider_clean,
                "external_recording_id": ext_id_clean,
                "sha256": probed.sha256_checksum[:16],
            },
        )
        db.commit()
    except Exception:
        db.rollback()
        try:
            storage.delete_object(object_key)
        except Exception:
            logger.exception("Failed cleanup after ingestion DB failure.")
        raise

    prefs = get_or_create_company_preferences(db, company_id=cid, settings=settings)
    should_run = (
        prefs.auto_run_pipeline_on_authorized_ingestion
        if start_pipeline is None
        else bool(start_pipeline)
    )
    run_res = None
    if should_run:
        run_res = start_complete_pipeline_for_recording(
            db,
            admin_user=admin_user,
            company_id=cid,
            recording_id=rec.id,
            requested_language=requested_language,
            force_recompute=False,
            trigger_source="INGESTION_WEBHOOK",
            settings=settings,
            ip_address=ip_address,
            user_agent=user_agent,
        )

    return AuthorizedRecordingIngestionResponse(
        recording_id=rec.id,
        deduplicated=False,
        source_type=rec.source_type,
        ingestion_provider=provider_clean,
        external_recording_id=ext_id_clean,
        pipeline_run=run_res,
        message="Authorized business recording validated, stored privately, and prepared for AI pipeline.",
    )


def _bucket_budget_inr(amount_inr: float) -> tuple[str, str]:
    if amount_inr < 5_000_000:
        return "UNDER_50L", "Under ₹50 L"
    if amount_inr < 7_500_000:
        return "50L_75L", "₹50 L – ₹75 L"
    if amount_inr < 10_000_000:
        return "75L_1CR", "₹75 L – ₹1 Cr"
    if amount_inr < 15_000_000:
        return "1CR_1_5CR", "₹1 Cr – ₹1.5 Cr"
    return "ABOVE_1_5CR", "Above ₹1.5 Cr"


def get_customer_insights_for_admin(
    db: Session,
    *,
    admin_user: User,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    employee_id: uuid.UUID | None = None,
    project_id: uuid.UUID | None = None,
) -> CustomerInsightsResponse:
    """Aggregate structured customer requirements, BHK preferences, budgets & project demand from stored AI results."""
    cid = admin_user.company_id
    stmt = (
        select(AudioRecording)
        .options(
            selectinload(AudioRecording.analysis_results),
            selectinload(AudioRecording.price_verification_results).selectinload(
                PriceVerificationResult.monetary_statements
            ),
            selectinload(AudioRecording.price_verification_results).selectinload(
                PriceVerificationResult.property_matches
            ),
        )
        .where(
            AudioRecording.company_id == cid,
            AudioRecording.status == "AVAILABLE",
        )
        .order_by(AudioRecording.recorded_at.desc().nulls_last(), AudioRecording.created_at.desc())
    )
    if employee_id is not None:
        stmt = stmt.where(AudioRecording.employee_id == employee_id)

    recs = db.scalars(stmt).unique().all()

    emp_ids = {r.employee_id for r in recs if r.employee_id is not None}
    cust_ids = {r.customer_id for r in recs if r.customer_id is not None}
    call_ids = {r.business_call_id for r in recs if r.business_call_id is not None}

    emp_names = (
        {
            u.id: ((u.profile.full_name if u.profile else None) or u.email)
            for u in db.scalars(
                select(User).options(selectinload(User.profile)).where(User.company_id == cid, User.id.in_(emp_ids))
            ).all()
        }
        if emp_ids
        else {}
    )
    cust_names = (
        {
            c.id: c.full_name
            for c in db.scalars(
                select(Customer).where(Customer.company_id == cid, Customer.id.in_(cust_ids))
            ).all()
        }
        if cust_ids
        else {}
    )
    sim_flags = (
        dict(
            db.execute(
                select(BusinessCall.id, BusinessCall.is_simulated).where(
                    BusinessCall.company_id == cid, BusinessCall.id.in_(call_ids)
                )
            ).all()
        )
        if call_ids
        else {}
    )
    proj_names = dict(
        db.execute(select(Project.id, Project.name).where(Project.company_id == cid)).all()
    )
    target_proj_name = proj_names.get(project_id) if project_id else None

    config_counts: dict[str, int] = defaultdict(int)
    budget_counts: dict[str, tuple[str, int]] = {}
    project_counts: dict[str, int] = defaultdict(int)
    req_counts: dict[str, int] = defaultdict(int)

    analyzed_count = 0
    with_req_count = 0
    with_budget_count = 0
    booking_or_visit_count = 0
    insight_items: list[CustomerConversationInsightItem] = []

    for r in recs:
        ref_dt = r.recorded_at or r.created_at
        if not _in_date_range(ref_dt, date_from, date_to):
            continue
        latest_an = r.analysis_results[0] if r.analysis_results else None
        if latest_an is None:
            continue
        latest_pv = r.price_verification_results[0] if r.price_verification_results else None

        discussed_projects: list[str] = []
        preferred_bhk: str | None = None
        for p in latest_an.discussed_properties_json or []:
            pname = str(p.get("project_name") or "").strip()
            if pname and pname not in discussed_projects:
                discussed_projects.append(pname)
            cfg_txt = str(p.get("property_configuration") or "").strip().upper()
            if cfg_txt and not preferred_bhk:
                preferred_bhk = cfg_txt

        if latest_pv:
            for m in latest_pv.property_matches:
                if m.project_id and m.project_id in proj_names:
                    pn = proj_names[m.project_id]
                    if pn not in discussed_projects:
                        discussed_projects.append(pn)

        if target_proj_name and target_proj_name.lower() not in [d.lower() for d in discussed_projects]:
            # Check property matches for project_id too
            matched_pid = bool(
                latest_pv and any(m.project_id == project_id for m in latest_pv.property_matches)
            )
            if not matched_pid:
                continue

        analyzed_count += 1
        reqs = [str(x).strip() for x in (latest_an.discussed_requirements_json or []) if str(x).strip()]
        commitments = [str(x).strip() for x in (latest_an.commitments_json or []) if str(x).strip()]

        if not preferred_bhk:
            for item in reqs:
                upper_i = item.upper()
                for cand in ("1 RK", "1 BHK", "2 BHK", "3 BHK", "4 BHK", "VILLA", "SHOP", "OFFICE", "PLOT"):
                    if cand in upper_i or cand.replace(" ", "") in upper_i:
                        preferred_bhk = cand
                        break
                if preferred_bhk:
                    break

        mentioned_budget_inr: str | None = None
        mentioned_budget_text: str | None = None
        if latest_pv:
            for ms in latest_pv.monetary_statements:
                if ms.classification == "CUSTOMER_BUDGET" and not ms.is_excluded_from_comparison:
                    if ms.normalized_amount_inr is not None and mentioned_budget_inr is None:
                        mentioned_budget_inr = str(ms.normalized_amount_inr)
                    if ms.raw_amount_text and not mentioned_budget_text:
                        mentioned_budget_text = ms.raw_amount_text
        if not mentioned_budget_text:
            for ma in latest_an.mentioned_amounts_json or []:
                if str(ma.get("classification") or "").upper() == "CUSTOMER_BUDGET":
                    mentioned_budget_text = str(ma.get("raw_text") or ma.get("context") or "").strip() or None
                    if mentioned_budget_text:
                        break

        summary_lower = (latest_an.conversation_overview or "").lower()
        commit_lower = " ".join(commitments).lower()
        site_visit = ("site visit" in summary_lower) or ("site visit" in commit_lower) or any(
            "visit" in x.lower() for x in reqs
        )
        booking_interest = (
            ("book" in summary_lower)
            or ("token" in summary_lower)
            or ("book" in commit_lower)
            or bool(
                latest_pv
                and any(
                    ms.classification == "BOOKING_TOKEN"
                    for ms in latest_pv.monetary_statements
                )
            )
        )

        if preferred_bhk:
            config_counts[preferred_bhk] += 1
        for pn in discussed_projects:
            project_counts[pn] += 1
        for rq in reqs:
            req_counts[rq] += 1
        if reqs or preferred_bhk:
            with_req_count += 1
        if mentioned_budget_inr is not None or mentioned_budget_text is not None:
            with_budget_count += 1
            if mentioned_budget_inr is not None:
                try:
                    b_key, b_label = _bucket_budget_inr(float(mentioned_budget_inr))
                    prev_cnt = budget_counts[b_key][1] if b_key in budget_counts else 0
                    budget_counts[b_key] = (b_label, prev_cnt + 1)
                except ValueError:
                    pass
        if booking_interest or site_visit:
            booking_or_visit_count += 1

        insight_items.append(
            CustomerConversationInsightItem(
                recording_id=r.id,
                business_call_id=r.business_call_id,
                source_type=r.source_type,
                is_simulated_call=bool(sim_flags.get(r.business_call_id, False))
                if r.business_call_id
                else False,
                customer_id=r.customer_id,
                customer_name=cust_names.get(r.customer_id) if r.customer_id else None,
                employee_id=r.employee_id,
                employee_name=emp_names.get(r.employee_id) if r.employee_id else None,
                recorded_at=ref_dt,
                preferred_bhk=preferred_bhk,
                mentioned_budget_inr=mentioned_budget_inr,
                mentioned_budget_text=mentioned_budget_text,
                discussed_projects=discussed_projects,
                discussed_requirements=reqs,
                follow_up_commitments=commitments,
                booking_interest=booking_interest,
                site_visit_discussed=site_visit,
                conversation_summary=(latest_an.conversation_overview or "").strip() or None,
            )
        )

    return CustomerInsightsResponse(
        analyzed_conversations_count=analyzed_count,
        conversations_with_requirements_count=with_req_count,
        conversations_with_budget_count=with_budget_count,
        booking_or_site_visit_signals_count=booking_or_visit_count,
        configurations_distribution=[
            ChartCountItem(label=k, count=v, key=k)
            for k, v in sorted(config_counts.items(), key=lambda x: x[1], reverse=True)
        ],
        budget_ranges_distribution=[
            ChartCountItem(label=lbl, count=cnt, key=b_k)
            for b_k, (lbl, cnt) in sorted(budget_counts.items())
        ],
        projects_distribution=[
            ChartCountItem(label=k, count=v, key=k)
            for k, v in sorted(project_counts.items(), key=lambda x: x[1], reverse=True)[:8]
        ],
        requirements_distribution=[
            ChartCountItem(label=k, count=v, key=k)
            for k, v in sorted(req_counts.items(), key=lambda x: x[1], reverse=True)[:10]
        ],
        items=insight_items[:40],
    )
