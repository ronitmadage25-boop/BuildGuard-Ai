"""Phase 6.1 Audio Ingestion, Durable Job Queue, Faster-Whisper Execution & Transcript Export Service."""

from __future__ import annotations

import logging
import time
import uuid
from datetime import datetime, timedelta, timezone
from typing import Iterable

from fastapi import HTTPException, status
from sqlalchemy import and_, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.config import Settings
from app.core.storage import get_storage_backend
from app.modules.audit.service import record_audit_log
from app.modules.calling.models import BusinessCall, CallRecording
from app.modules.crm.models import Customer
from app.modules.identity.models import EmployeeProfile, User
from app.modules.transcription.audio_pipeline import (
    prepare_whisper_input_wav,
    probe_and_validate_audio,
    sanitize_display_filename,
)
from app.modules.transcription.engine import (
    TranscriptionEngineProtocol,
    TranscriptionInferenceOutput,
    get_default_transcription_engine,
)
from app.modules.transcription.models import (
    AudioRecording,
    ConversationAnalysisJob,
    AiPipelineRun,
    ConversationAnalysisResult,
    PriceVerificationResult,
    PropertyPriceVerificationJob,
    SpeakerDiarizationJob,
    SpeakerDiarizationResult,
    TranscriptionJob,
    TranscriptionResult,
    TranscriptionSegment,
    UnifiedAiReport,
)
from app.modules.transcription.analysis_service import (
    _evaluate_dynamic_staleness,
    _job_to_schema as _analysis_job_to_schema,
    _result_to_schema as _analysis_result_to_schema,
    mark_analyses_stale_for_recording,
)
from app.modules.transcription.price_verification_service import (
    mark_price_verifications_stale_for_recording,
)
from app.modules.transcription.diarization_service import (
    _job_to_schema as _diarization_job_to_schema,
    _result_to_schema as _diarization_result_to_schema,
)
from app.modules.transcription.schemas import (
    AudioRecordingDetailResponse,
    AudioRecordingResponse,
    PaginatedAudioRecordingsResponse,
    TranscriptionJobResponse,
    TranscriptionOverviewResponse,
    TranscriptionResultResponse,
    TranscriptionSegmentResponse,
)

logger = logging.getLogger(__name__)


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _sanitize_error_message(exc: Exception) -> str:
    raw = str(exc).strip() or exc.__class__.__name__
    cleaned = " ".join(raw.split())
    return cleaned[:950]


def _resolve_company_user_names(
    db: Session, *, company_id: uuid.UUID, user_ids: Iterable[uuid.UUID | None]
) -> dict[uuid.UUID, str]:
    ids = {uid for uid in user_ids if uid is not None}
    if not ids:
        return {}
    rows = db.execute(
        select(User.id, EmployeeProfile.full_name, User.email)
        .outerjoin(EmployeeProfile, EmployeeProfile.user_id == User.id)
        .where(User.company_id == company_id, User.id.in_(ids))
    ).all()
    return {uid: (full_name or email) for uid, full_name, email in rows}


def _resolve_company_customer_names(
    db: Session, *, company_id: uuid.UUID, customer_ids: Iterable[uuid.UUID | None]
) -> dict[uuid.UUID, str]:
    ids = {cid for cid in customer_ids if cid is not None}
    if not ids:
        return {}
    rows = db.execute(
        select(Customer.id, Customer.full_name).where(
            Customer.company_id == company_id, Customer.id.in_(ids)
        )
    ).all()
    return {cid: name for cid, name in rows}


def _job_to_schema(job: TranscriptionJob) -> TranscriptionJobResponse:
    return TranscriptionJobResponse(
        id=job.id,
        company_id=job.company_id,
        audio_recording_id=job.audio_recording_id,
        requested_by_user_id=job.requested_by_user_id,
        status=job.status,
        attempt_number=job.attempt_number,
        max_attempts=job.max_attempts,
        worker_id=job.worker_id,
        model_name=job.model_name,
        device=job.device,
        compute_type=job.compute_type,
        requested_language=job.requested_language,
        error_message=job.error_message,
        queued_at=job.queued_at,
        started_at=job.started_at,
        heartbeat_at=job.heartbeat_at,
        completed_at=job.completed_at,
        processing_duration_seconds=job.processing_duration_seconds,
        created_at=job.created_at,
        updated_at=job.updated_at,
    )


def _segment_to_schema(seg: TranscriptionSegment) -> TranscriptionSegmentResponse:
    return TranscriptionSegmentResponse(
        id=seg.id,
        sequence_index=seg.sequence_index,
        start_seconds=seg.start_seconds,
        end_seconds=seg.end_seconds,
        text=seg.text,
        avg_logprob=seg.avg_logprob,
        no_speech_prob=seg.no_speech_prob,
        compression_ratio=seg.compression_ratio,
        words_json=seg.words_json,
    )


def _result_to_schema(
    res: TranscriptionResult, segments: list[TranscriptionSegment] | None = None
) -> TranscriptionResultResponse:
    segs = segments if segments is not None else list(res.segments)
    return TranscriptionResultResponse(
        id=res.id,
        audio_recording_id=res.audio_recording_id,
        transcription_job_id=res.transcription_job_id,
        full_text=res.full_text,
        detected_language=res.detected_language,
        language_probability=res.language_probability,
        audio_duration_seconds=res.audio_duration_seconds,
        model_name=res.model_name,
        compute_type=res.compute_type,
        processing_duration_seconds=res.processing_duration_seconds,
        vad_filter_used=res.vad_filter_used,
        segment_count=res.segment_count,
        created_at=res.created_at,
        segments=[_segment_to_schema(s) for s in segs],
    )


def _recording_to_summary(
    rec: AudioRecording,
    *,
    user_names: dict[uuid.UUID, str],
    customer_names: dict[uuid.UUID, str],
) -> AudioRecordingResponse:
    latest_job = rec.jobs[0] if rec.jobs else None
    latest_res = rec.results[0] if rec.results else None
    latest_diar_job = rec.diarization_jobs[0] if rec.diarization_jobs else None
    latest_diar_res = rec.diarization_results[0] if rec.diarization_results else None
    latest_analysis_job = rec.analysis_jobs[0] if rec.analysis_jobs else None
    latest_analysis_res = rec.analysis_results[0] if rec.analysis_results else None
    latest_pv_job = rec.price_verification_jobs[0] if rec.price_verification_jobs else None
    latest_pv_res = rec.price_verification_results[0] if rec.price_verification_results else None
    latest_pipe_run = rec.pipeline_runs[0] if rec.pipeline_runs else None
    latest_rep = rec.unified_reports[0] if rec.unified_reports else None
    pv_disc_count: int | None = None
    if latest_pv_res is not None:
        pv_disc_count = sum(
            1
            for f in latest_pv_res.findings
            if f.outcome
            in (
                "POTENTIAL_OVERQUOTE",
                "POTENTIAL_UNAUTHORIZED_DISCOUNT",
                "UNVERIFIED_ADDITIONAL_CHARGE",
            )
        )
    return AudioRecordingResponse(
        id=rec.id,
        company_id=rec.company_id,
        uploaded_by_user_id=rec.uploaded_by_user_id,
        uploaded_by_name=user_names.get(rec.uploaded_by_user_id)
        if rec.uploaded_by_user_id
        else None,
        customer_id=rec.customer_id,
        customer_name=customer_names.get(rec.customer_id) if rec.customer_id else None,
        employee_id=rec.employee_id,
        employee_name=user_names.get(rec.employee_id) if rec.employee_id else None,
        business_call_id=rec.business_call_id,
        call_recording_id=rec.call_recording_id,
        title=rec.title,
        source_type=rec.source_type,
        notes=rec.notes,
        recorded_at=rec.recorded_at,
        consent_confirmed=rec.consent_confirmed,
        consent_confirmed_at=rec.consent_confirmed_at,
        original_filename=rec.original_filename,
        mime_type=rec.mime_type,
        size_bytes=rec.size_bytes,
        sha256_checksum=rec.sha256_checksum,
        duration_seconds=rec.duration_seconds,
        sample_rate=rec.sample_rate,
        channels=rec.channels,
        status=rec.status,
        retention_expires_at=rec.retention_expires_at,
        deleted_at=rec.deleted_at,
        deletion_reason=rec.deletion_reason,
        created_at=rec.created_at,
        updated_at=rec.updated_at,
        latest_job=_job_to_schema(latest_job) if latest_job else None,
        detected_language=latest_res.detected_language if latest_res else None,
        language_probability=latest_res.language_probability if latest_res else None,
        processing_duration_seconds=latest_res.processing_duration_seconds
        if latest_res
        else None,
        segment_count=latest_res.segment_count if latest_res else None,
        diarization_status=latest_diar_job.status if latest_diar_job else "NOT_STARTED",
        detected_speaker_count=latest_diar_res.detected_speaker_count
        if latest_diar_res
        else None,
        possible_additional_speaker=latest_diar_res.possible_additional_speaker
        if latest_diar_res
        else False,
        latest_diarization_job=_diarization_job_to_schema(latest_diar_job)
        if latest_diar_job
        else None,
        analysis_status=latest_analysis_job.status if latest_analysis_job else "NOT_STARTED",
        analysis_priority=latest_analysis_res.overall_priority
        if latest_analysis_res
        else None,
        analysis_findings_count=len(latest_analysis_res.findings)
        if latest_analysis_res is not None
        else None,
        analysis_is_stale=bool(latest_analysis_res.is_stale)
        if latest_analysis_res is not None
        else False,
        latest_analysis_job=_analysis_job_to_schema(latest_analysis_job)
        if latest_analysis_job
        else None,
        price_verification_status=latest_pv_job.status if latest_pv_job else "NOT_STARTED",
        price_verification_outcome=latest_pv_res.overall_outcome if latest_pv_res else None,
        price_verification_priority=latest_pv_res.review_priority if latest_pv_res else None,
        price_verification_is_stale=bool(latest_pv_res.is_stale)
        if latest_pv_res is not None
        else False,
        price_discrepancy_count=pv_disc_count,
        pipeline_status=latest_pipe_run.overall_status if latest_pipe_run else "NOT_STARTED",
        pipeline_completed_stages=latest_pipe_run.completed_stages_count if latest_pipe_run else 0,
        pipeline_total_stages=latest_pipe_run.total_stages_count if latest_pipe_run else 8,
        latest_report_version=latest_rep.report_version if latest_rep else None,
        ingestion_provider=rec.ingestion_provider,
    )


def _validate_company_entities(
    db: Session,
    *,
    company_id: uuid.UUID,
    customer_id: uuid.UUID | None,
    employee_id: uuid.UUID | None,
    business_call_id: uuid.UUID | None,
) -> None:
    if customer_id is not None:
        cust = db.scalar(
            select(Customer.id).where(
                Customer.id == customer_id, Customer.company_id == company_id
            )
        )
        if cust is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Selected customer was not found in your company.",
            )
    if employee_id is not None:
        emp = db.scalar(
            select(User.id).where(
                User.id == employee_id, User.company_id == company_id
            )
        )
        if emp is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Selected employee was not found in your company.",
            )
    if business_call_id is not None:
        bcall = db.scalar(
            select(BusinessCall.id).where(
                BusinessCall.id == business_call_id,
                BusinessCall.company_id == company_id,
            )
        )
        if bcall is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Selected business call was not found in your company.",
            )


def upload_manual_audio_recording(
    db: Session,
    *,
    admin_user: User,
    settings: Settings,
    file_bytes: bytes,
    original_filename: str | None,
    declared_mime: str | None,
    title: str,
    consent_confirmed: bool,
    customer_id: uuid.UUID | None = None,
    employee_id: uuid.UUID | None = None,
    business_call_id: uuid.UUID | None = None,
    recorded_at: datetime | None = None,
    notes: str | None = None,
    start_transcription: bool = True,
    run_complete_pipeline: bool | None = None,
    requested_language: str = "auto",
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> AudioRecordingDetailResponse:
    if not consent_confirmed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Administrator must confirm recording notice and participant consent prior to upload.",
        )

    clean_title = " ".join((title or "").split()).strip()
    if len(clean_title) < 2:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Recording title must be at least 2 characters.",
        )

    _validate_company_entities(
        db,
        company_id=admin_user.company_id,
        customer_id=customer_id,
        employee_id=employee_id,
        business_call_id=business_call_id,
    )

    max_size_bytes = max(1, settings.max_audio_upload_mb) * 1024 * 1024
    max_duration_seconds = float(max(1, settings.max_audio_duration_minutes) * 60)
    probed = probe_and_validate_audio(
        content=file_bytes,
        original_filename=original_filename,
        declared_mime=declared_mime,
        max_size_bytes=max_size_bytes,
        max_duration_seconds=max_duration_seconds,
    )

    storage = get_storage_backend(settings)
    object_key = storage.save_bytes(
        company_id=admin_user.company_id,
        category="ai_recordings",
        extension=probed.extension,
        content=file_bytes,
    )

    now = utc_now()
    retention_days = max(1, settings.recording_retention_days)
    rec = AudioRecording(
        company_id=admin_user.company_id,
        uploaded_by_user_id=admin_user.id,
        customer_id=customer_id,
        employee_id=employee_id,
        business_call_id=business_call_id,
        title=clean_title[:200],
        source_type="MANUAL_UPLOAD",
        notes=(notes or "").strip() or None,
        recorded_at=recorded_at,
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
        retention_expires_at=now + timedelta(days=retention_days),
    )

    try:
        db.add(rec)
        db.flush()

        from app.modules.transcription.pipeline_service import (
            get_or_create_company_preferences,
            start_complete_pipeline_for_recording,
        )

        prefs = get_or_create_company_preferences(
            db, company_id=admin_user.company_id, settings=settings
        )
        should_run_full_pipeline = (
            bool(run_complete_pipeline)
            if run_complete_pipeline is not None
            else bool(prefs.auto_run_pipeline_on_manual_upload)
        )

        job: TranscriptionJob | None = None
        if start_transcription and not should_run_full_pipeline:
            if not settings.ai_transcription_enabled:
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="AI transcription is currently disabled in server configuration.",
                )
            job = _create_job_row(
                db,
                company_id=admin_user.company_id,
                audio_recording_id=rec.id,
                requested_by_user_id=admin_user.id,
                requested_language=requested_language,
                settings=settings,
            )

        record_audit_log(
            db,
            action="AI_AUDIO_UPLOADED",
            resource_type="AUDIO_RECORDING",
            company_id=admin_user.company_id,
            actor_user_id=admin_user.id,
            actor_role="ADMIN",
            resource_id=str(rec.id),
            ip_address=ip_address,
            user_agent=user_agent,
            details={
                "source_type": rec.source_type,
                "mime_type": rec.mime_type,
                "size_bytes": rec.size_bytes,
                "duration_seconds": rec.duration_seconds,
                "auto_queued_job_id": str(job.id) if job else None,
                "run_complete_pipeline": should_run_full_pipeline,
            },
        )
        db.commit()
    except Exception:
        db.rollback()
        try:
            storage.delete_object(object_key)
        except Exception:
            logger.exception("Failed to clean up audio object after DB rollback.")
        raise

    if should_run_full_pipeline:
        start_complete_pipeline_for_recording(
            db,
            admin_user=admin_user,
            company_id=admin_user.company_id,
            recording_id=rec.id,
            requested_language=requested_language,
            force_recompute=False,
            trigger_source="AUTO_ON_UPLOAD" if run_complete_pipeline is None else "MANUAL_PIPELINE",
            settings=settings,
            ip_address=ip_address,
            user_agent=user_agent,
        )

    return get_recording_detail_for_admin(db, admin_user=admin_user, recording_id=rec.id)


def ingest_exotel_call_recording_for_transcription(
    db: Session,
    *,
    call_recording: CallRecording,
    business_call: BusinessCall,
    admin_user: User,
    settings: Settings,
) -> AudioRecordingDetailResponse:
    """Reusable pipeline bridge for future real Exotel recordings (never auto-runs on MOCK calls)."""
    if business_call.is_simulated:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Synthetic MOCK call recordings cannot be processed as real conversations.",
        )
    if call_recording.status != "AVAILABLE" or not call_recording.object_key:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Call recording audio is not currently available.",
        )

    existing = db.scalar(
        select(AudioRecording).where(
            AudioRecording.call_recording_id == call_recording.id,
            AudioRecording.company_id == admin_user.company_id,
        )
    )
    if existing is not None:
        return get_recording_detail_for_admin(
            db, admin_user=admin_user, recording_id=existing.id
        )

    rec = AudioRecording(
        company_id=admin_user.company_id,
        uploaded_by_user_id=admin_user.id,
        customer_id=business_call.customer_id,
        employee_id=business_call.employee_id,
        business_call_id=business_call.id,
        call_recording_id=call_recording.id,
        title=f"Business Call {business_call.initiated_at.strftime('%Y-%m-%d %H:%M')}",
        source_type="EXOTEL_RECORDING",
        recorded_at=business_call.initiated_at,
        consent_confirmed=True,
        consent_confirmed_by_user_id=admin_user.id,
        consent_confirmed_at=utc_now(),
        original_filename=f"exotel_call_{business_call.id}.wav",
        storage_backend=call_recording.storage_backend,
        object_key=call_recording.object_key,
        mime_type=call_recording.mime_type or "audio/wav",
        size_bytes=call_recording.size_bytes or 0,
        sha256_checksum=call_recording.sha256_checksum or "",
        duration_seconds=float(call_recording.duration_seconds or 0),
        channels=2 if call_recording.recording_channels == "dual" else 1,
        status="AVAILABLE",
        retention_expires_at=call_recording.retention_expires_at,
    )
    db.add(rec)
    db.flush()
    if settings.ai_transcription_enabled:
        _create_job_row(
            db,
            company_id=admin_user.company_id,
            audio_recording_id=rec.id,
            requested_by_user_id=admin_user.id,
            requested_language=settings.whisper_language,
            settings=settings,
        )
    db.commit()
    return get_recording_detail_for_admin(db, admin_user=admin_user, recording_id=rec.id)


def _create_job_row(
    db: Session,
    *,
    company_id: uuid.UUID,
    audio_recording_id: uuid.UUID,
    requested_by_user_id: uuid.UUID | None,
    requested_language: str,
    settings: Settings,
) -> TranscriptionJob:
    lang = (requested_language or settings.whisper_language or "auto").strip().lower() or "auto"
    job = TranscriptionJob(
        company_id=company_id,
        audio_recording_id=audio_recording_id,
        requested_by_user_id=requested_by_user_id,
        status="QUEUED",
        attempt_number=1,
        max_attempts=max(1, settings.transcription_max_retries),
        model_name=settings.whisper_model,
        device=settings.whisper_device,
        compute_type=settings.whisper_compute_type,
        requested_language=lang[:16],
        queued_at=utc_now(),
    )
    db.add(job)
    db.flush()
    return job


def start_transcription_job_for_admin(
    db: Session,
    *,
    admin_user: User,
    recording_id: uuid.UUID,
    requested_language: str,
    settings: Settings,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> TranscriptionJobResponse:
    if not settings.ai_transcription_enabled:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="AI transcription is disabled by environment configuration.",
        )

    rec = db.scalar(
        select(AudioRecording).where(
            AudioRecording.id == recording_id,
            AudioRecording.company_id == admin_user.company_id,
        )
    )
    if rec is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Audio recording not found.",
        )
    if rec.status != "AVAILABLE" or not rec.object_key:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Audio file is deleted or unavailable for transcription.",
        )

    active = db.scalar(
        select(TranscriptionJob).where(
            TranscriptionJob.audio_recording_id == rec.id,
            TranscriptionJob.status.in_(("QUEUED", "PROCESSING")),
        )
    )
    if active is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Transcription job is already {active.status.lower()} for this recording.",
        )

    try:
        job = _create_job_row(
            db,
            company_id=admin_user.company_id,
            audio_recording_id=rec.id,
            requested_by_user_id=admin_user.id,
            requested_language=requested_language,
            settings=settings,
        )
        record_audit_log(
            db,
            action="AI_TRANSCRIPTION_QUEUED",
            resource_type="TRANSCRIPTION_JOB",
            company_id=admin_user.company_id,
            actor_user_id=admin_user.id,
            actor_role="ADMIN",
            resource_id=str(job.id),
            ip_address=ip_address,
            user_agent=user_agent,
            details={"recording_id": str(rec.id), "model": job.model_name},
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An active transcription job is already queued for this recording.",
        ) from exc

    db.refresh(job)
    return _job_to_schema(job)


def retry_transcription_job_for_admin(
    db: Session,
    *,
    admin_user: User,
    job_id: uuid.UUID,
    settings: Settings,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> TranscriptionJobResponse:
    job = db.scalar(
        select(TranscriptionJob).where(
            TranscriptionJob.id == job_id,
            TranscriptionJob.company_id == admin_user.company_id,
        )
    )
    if job is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Transcription job not found.",
        )
    if job.status in ("QUEUED", "PROCESSING"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Job is currently {job.status.lower()} and cannot be retried.",
        )
    if job.status == "COMPLETED":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Completed job already succeeded; start a new job on the recording instead.",
        )

    rec = db.scalar(
        select(AudioRecording).where(
            AudioRecording.id == job.audio_recording_id,
            AudioRecording.company_id == admin_user.company_id,
        )
    )
    if rec is None or rec.status != "AVAILABLE" or not rec.object_key:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Associated audio file is missing or deleted.",
        )

    other_active = db.scalar(
        select(TranscriptionJob).where(
            TranscriptionJob.audio_recording_id == rec.id,
            TranscriptionJob.status.in_(("QUEUED", "PROCESSING")),
        )
    )
    if other_active is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Another transcription job is already running for this recording.",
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
        action="AI_TRANSCRIPTION_RETRIED",
        resource_type="TRANSCRIPTION_JOB",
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


def get_transcription_overview_for_admin(
    db: Session, *, admin_user: User, settings: Settings
) -> TranscriptionOverviewResponse:
    cid = admin_user.company_id
    total_rec = db.scalar(
        select(func.count(AudioRecording.id)).where(AudioRecording.company_id == cid)
    ) or 0
    avail_rec = db.scalar(
        select(func.count(AudioRecording.id)).where(
            AudioRecording.company_id == cid, AudioRecording.status == "AVAILABLE"
        )
    ) or 0

    status_rows = db.execute(
        select(TranscriptionJob.status, func.count(TranscriptionJob.id))
        .where(TranscriptionJob.company_id == cid)
        .group_by(TranscriptionJob.status)
    ).all()
    counts = {st: int(cnt) for st, cnt in status_rows}

    processed_sec = db.scalar(
        select(func.coalesce(func.sum(TranscriptionResult.audio_duration_seconds), 0.0)).where(
            TranscriptionResult.company_id == cid
        )
    ) or 0.0

    langs = db.scalars(
        select(TranscriptionResult.detected_language)
        .where(
            TranscriptionResult.company_id == cid,
            TranscriptionResult.detected_language.is_not(None),
        )
        .distinct()
        .order_by(TranscriptionResult.detected_language)
    ).all()

    diar_rows = db.execute(
        select(SpeakerDiarizationJob.status, func.count(SpeakerDiarizationJob.id))
        .where(SpeakerDiarizationJob.company_id == cid)
        .group_by(SpeakerDiarizationJob.status)
    ).all()
    diar_counts = {st: int(cnt) for st, cnt in diar_rows}

    analysis_rows = db.execute(
        select(ConversationAnalysisJob.status, func.count(ConversationAnalysisJob.id))
        .where(ConversationAnalysisJob.company_id == cid)
        .group_by(ConversationAnalysisJob.status)
    ).all()
    analysis_counts = {st: int(cnt) for st, cnt in analysis_rows}

    latest_analysis_subq = (
        select(
            ConversationAnalysisResult.audio_recording_id,
            ConversationAnalysisResult.overall_priority,
            func.row_number()
            .over(
                partition_by=ConversationAnalysisResult.audio_recording_id,
                order_by=ConversationAnalysisResult.created_at.desc(),
            )
            .label("rn"),
        )
        .where(ConversationAnalysisResult.company_id == cid)
        .subquery()
    )
    analysis_high_priority = db.scalar(
        select(func.count())
        .select_from(latest_analysis_subq)
        .where(
            latest_analysis_subq.c.rn == 1,
            latest_analysis_subq.c.overall_priority == "HIGH",
        )
    ) or 0

    pv_rows = db.execute(
        select(PropertyPriceVerificationJob.status, func.count(PropertyPriceVerificationJob.id))
        .where(PropertyPriceVerificationJob.company_id == cid)
        .group_by(PropertyPriceVerificationJob.status)
    ).all()
    pv_counts = {st: int(cnt) for st, cnt in pv_rows}

    latest_pv_subq = (
        select(
            PriceVerificationResult.audio_recording_id,
            PriceVerificationResult.overall_outcome,
            PriceVerificationResult.review_priority,
            func.row_number()
            .over(
                partition_by=PriceVerificationResult.audio_recording_id,
                order_by=PriceVerificationResult.created_at.desc(),
            )
            .label("rn"),
        )
        .where(PriceVerificationResult.company_id == cid)
        .subquery()
    )
    pv_high_count = db.scalar(
        select(func.count())
        .select_from(latest_pv_subq)
        .where(
            latest_pv_subq.c.rn == 1,
            latest_pv_subq.c.overall_outcome.in_(
                (
                    "POTENTIAL_OVERQUOTE",
                    "POTENTIAL_UNAUTHORIZED_DISCOUNT",
                    "UNVERIFIED_ADDITIONAL_CHARGE",
                )
            ),
        )
    ) or 0

    return TranscriptionOverviewResponse(
        ai_transcription_enabled=settings.ai_transcription_enabled,
        whisper_model=settings.whisper_model,
        whisper_device=settings.whisper_device,
        whisper_compute_type=settings.whisper_compute_type,
        total_recordings=int(total_rec),
        available_recordings=int(avail_rec),
        queued_jobs=counts.get("QUEUED", 0),
        processing_jobs=counts.get("PROCESSING", 0),
        completed_transcriptions=counts.get("COMPLETED", 0),
        failed_jobs=counts.get("FAILED", 0),
        total_processed_audio_seconds=round(float(processed_sec), 2),
        languages_detected=[str(l) for l in langs if l],
        diarization_enabled=settings.diarization_enabled,
        diarization_model=settings.diarization_model,
        diarization_completed_count=diar_counts.get("COMPLETED", 0),
        diarization_active_jobs=diar_counts.get("QUEUED", 0) + diar_counts.get("PROCESSING", 0),
        ai_analysis_enabled=settings.ai_analysis_enabled,
        analysis_model=settings.ollama_model,
        analysis_completed_count=analysis_counts.get("COMPLETED", 0),
        analysis_high_priority_count=int(analysis_high_priority),
        analysis_active_jobs=analysis_counts.get("QUEUED", 0)
        + analysis_counts.get("PROCESSING", 0),
        price_verification_enabled=settings.price_verification_enabled,
        price_verification_completed_count=pv_counts.get("COMPLETED", 0),
        price_discrepancy_high_count=int(pv_high_count),
        price_verification_active_jobs=pv_counts.get("QUEUED", 0)
        + pv_counts.get("PROCESSING", 0),
    )


def list_audio_recordings_for_admin(
    db: Session,
    *,
    admin_user: User,
    search: str | None = None,
    job_status: str | None = None,
    language: str | None = None,
    source_type: str | None = None,
    include_deleted: bool = False,
    page: int = 1,
    page_size: int = 20,
) -> PaginatedAudioRecordingsResponse:
    cid = admin_user.company_id
    stmt = select(AudioRecording).where(AudioRecording.company_id == cid)
    if not include_deleted:
        stmt = stmt.where(AudioRecording.status == "AVAILABLE")
    if source_type:
        stmt = stmt.where(AudioRecording.source_type == source_type)
    if search and search.strip():
        like = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                AudioRecording.title.ilike(like),
                AudioRecording.original_filename.ilike(like),
                AudioRecording.notes.ilike(like),
            )
        )
    if job_status:
        latest_job_status_sq = (
            select(TranscriptionJob.status)
            .where(TranscriptionJob.audio_recording_id == AudioRecording.id)
            .order_by(TranscriptionJob.created_at.desc())
            .limit(1)
            .scalar_subquery()
        )
        if job_status == "UNPROCESSED":
            stmt = stmt.where(latest_job_status_sq.is_(None))
        else:
            stmt = stmt.where(latest_job_status_sq == job_status)
    if language:
        latest_lang_sq = (
            select(TranscriptionResult.detected_language)
            .where(TranscriptionResult.audio_recording_id == AudioRecording.id)
            .order_by(TranscriptionResult.created_at.desc())
            .limit(1)
            .scalar_subquery()
        )
        stmt = stmt.where(latest_lang_sq == language.strip().lower())

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = (
        db.scalars(
            stmt.options(
                selectinload(AudioRecording.jobs),
                selectinload(AudioRecording.results),
                selectinload(AudioRecording.diarization_jobs),
                selectinload(AudioRecording.diarization_results),
                selectinload(AudioRecording.analysis_jobs),
                selectinload(AudioRecording.analysis_results).selectinload(
                    ConversationAnalysisResult.findings
                ),
                selectinload(AudioRecording.price_verification_jobs),
                selectinload(AudioRecording.price_verification_results).selectinload(
                    PriceVerificationResult.findings
                ),
                selectinload(AudioRecording.pipeline_runs).selectinload(
                    AiPipelineRun.stages
                ),
                selectinload(AudioRecording.unified_reports),
            )
            .order_by(AudioRecording.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .unique()
        .all()
    )

    user_names = _resolve_company_user_names(
        db,
        company_id=cid,
        user_ids=[
            uid
            for r in rows
            for uid in (r.uploaded_by_user_id, r.employee_id)
        ],
    )
    customer_names = _resolve_company_customer_names(
        db, company_id=cid, customer_ids=[r.customer_id for r in rows]
    )

    return PaginatedAudioRecordingsResponse(
        items=[
            _recording_to_summary(
                r, user_names=user_names, customer_names=customer_names
            )
            for r in rows
        ],
        total=int(total),
        page=page,
        page_size=page_size,
    )


def get_recording_detail_for_admin(
    db: Session,
    *,
    admin_user: User,
    recording_id: uuid.UUID,
) -> AudioRecordingDetailResponse:
    rec = db.scalar(
        select(AudioRecording)
        .options(
            selectinload(AudioRecording.jobs),
            selectinload(AudioRecording.results).selectinload(TranscriptionResult.segments),
            selectinload(AudioRecording.diarization_jobs),
            selectinload(AudioRecording.diarization_results).selectinload(
                SpeakerDiarizationResult.speakers
            ),
            selectinload(AudioRecording.diarization_results).selectinload(
                SpeakerDiarizationResult.intervals
            ),
            selectinload(AudioRecording.diarization_results).selectinload(
                SpeakerDiarizationResult.attributed_segments
            ),
            selectinload(AudioRecording.analysis_jobs),
            selectinload(AudioRecording.analysis_results).selectinload(
                ConversationAnalysisResult.findings
            ),
            selectinload(AudioRecording.transcript_corrections),
            selectinload(AudioRecording.price_verification_jobs),
            selectinload(AudioRecording.price_verification_results).selectinload(
                PriceVerificationResult.findings
            ),
            selectinload(AudioRecording.pipeline_runs).selectinload(
                AiPipelineRun.stages
            ),
            selectinload(AudioRecording.unified_reports),
        )
        .where(
            AudioRecording.id == recording_id,
            AudioRecording.company_id == admin_user.company_id,
        )
    )
    if rec is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Audio recording not found.",
        )

    user_names = _resolve_company_user_names(
        db,
        company_id=admin_user.company_id,
        user_ids=(rec.uploaded_by_user_id, rec.employee_id),
    )
    customer_names = _resolve_company_customer_names(
        db, company_id=admin_user.company_id, customer_ids=(rec.customer_id,)
    )
    summary = _recording_to_summary(
        rec, user_names=user_names, customer_names=customer_names
    )
    latest_res = rec.results[0] if rec.results else None
    latest_diar = rec.diarization_results[0] if rec.diarization_results else None
    latest_analysis = rec.analysis_results[0] if rec.analysis_results else None
    analysis_is_stale = False
    analysis_stale_reason = None
    if latest_analysis is not None:
        analysis_is_stale, analysis_stale_reason = _evaluate_dynamic_staleness(
            db,
            res=latest_analysis,
            latest_tx=latest_res,
            latest_diar=latest_diar,
            corrections=list(rec.transcript_corrections),
        )
    from app.modules.transcription.pipeline_service import (
        pipeline_run_to_schema,
        report_to_schema,
    )

    latest_pipe_run = rec.pipeline_runs[0] if rec.pipeline_runs else None
    latest_rep = rec.unified_reports[0] if rec.unified_reports else None
    return AudioRecordingDetailResponse(
        **summary.model_dump(),
        jobs=[_job_to_schema(j) for j in rec.jobs],
        latest_result=_result_to_schema(latest_res) if latest_res else None,
        diarization_jobs=[_diarization_job_to_schema(j) for j in rec.diarization_jobs],
        latest_diarization_result=_diarization_result_to_schema(
            latest_diar,
            latest_transcription_result_id=latest_res.id if latest_res else None,
        )
        if latest_diar
        else None,
        analysis_jobs=[_analysis_job_to_schema(j) for j in rec.analysis_jobs],
        latest_analysis_result=_analysis_result_to_schema(
            latest_analysis,
            is_stale=analysis_is_stale,
            stale_reason=analysis_stale_reason,
        )
        if latest_analysis
        else None,
        latest_pipeline_run=pipeline_run_to_schema(latest_pipe_run, recording_title=rec.title)
        if latest_pipe_run
        else None,
        latest_report=report_to_schema(latest_rep) if latest_rep else None,
    )


def get_job_status_for_admin(
    db: Session, *, admin_user: User, job_id: uuid.UUID
) -> TranscriptionJobResponse:
    job = db.scalar(
        select(TranscriptionJob).where(
            TranscriptionJob.id == job_id,
            TranscriptionJob.company_id == admin_user.company_id,
        )
    )
    if job is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Transcription job not found.",
        )
    return _job_to_schema(job)


def get_transcript_for_admin(
    db: Session,
    *,
    admin_user: User,
    recording_id: uuid.UUID,
    search: str | None = None,
) -> TranscriptionResultResponse:
    rec = db.scalar(
        select(AudioRecording.id).where(
            AudioRecording.id == recording_id,
            AudioRecording.company_id == admin_user.company_id,
        )
    )
    if rec is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Audio recording not found.",
        )

    res = db.scalar(
        select(TranscriptionResult)
        .options(selectinload(TranscriptionResult.segments))
        .where(
            TranscriptionResult.audio_recording_id == recording_id,
            TranscriptionResult.company_id == admin_user.company_id,
        )
        .order_by(TranscriptionResult.created_at.desc())
        .limit(1)
    )
    if res is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Transcript is not available yet for this recording.",
        )

    segments = list(res.segments)
    if search and search.strip():
        q = search.strip().lower()
        segments = [s for s in segments if q in s.text.lower()]

    return _result_to_schema(res, segments=segments)


def load_recording_bytes_for_admin(
    db: Session,
    *,
    admin_user: User,
    recording_id: uuid.UUID,
    settings: Settings,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> tuple[AudioRecording, bytes]:
    rec = db.scalar(
        select(AudioRecording).where(
            AudioRecording.id == recording_id,
            AudioRecording.company_id == admin_user.company_id,
        )
    )
    if rec is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Audio recording not found.",
        )
    if rec.status != "AVAILABLE" or not rec.object_key:
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail="Audio recording has been deleted or purged.",
        )

    storage = get_storage_backend(settings)
    try:
        content = storage.read_bytes(rec.object_key)
    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Stored audio file is missing on server.",
        ) from exc

    record_audit_log(
        db,
        action="AI_AUDIO_STREAMED",
        resource_type="AUDIO_RECORDING",
        company_id=admin_user.company_id,
        actor_user_id=admin_user.id,
        actor_role="ADMIN",
        resource_id=str(rec.id),
        ip_address=ip_address,
        user_agent=user_agent,
        details={"mime_type": rec.mime_type},
    )
    db.commit()
    return rec, content


def delete_manual_recording_for_admin(
    db: Session,
    *,
    admin_user: User,
    recording_id: uuid.UUID,
    reason: str,
    settings: Settings,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> AudioRecordingResponse:
    rec = db.scalar(
        select(AudioRecording)
        .options(
            selectinload(AudioRecording.jobs),
            selectinload(AudioRecording.results),
            selectinload(AudioRecording.diarization_jobs),
            selectinload(AudioRecording.diarization_results),
            selectinload(AudioRecording.analysis_jobs),
            selectinload(AudioRecording.analysis_results),
            selectinload(AudioRecording.transcript_corrections),
            selectinload(AudioRecording.price_verification_jobs),
            selectinload(AudioRecording.price_verification_results),
            selectinload(AudioRecording.pipeline_runs),
            selectinload(AudioRecording.unified_reports),
            selectinload(AudioRecording.notifications),
        )
        .where(
            AudioRecording.id == recording_id,
            AudioRecording.company_id == admin_user.company_id,
        )
    )
    if rec is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Audio recording not found.",
        )
    if rec.source_type not in ("MANUAL_UPLOAD", "AUTHORIZED_DEVICE_RECORDING"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Linked business call recordings must be deleted via Calling governance endpoints.",
        )

    has_processing = (
        any(j.status == "PROCESSING" for j in rec.jobs)
        or any(dj.status == "PROCESSING" for dj in rec.diarization_jobs)
        or any(aj.status == "PROCESSING" for aj in rec.analysis_jobs)
        or any(pvj.status == "PROCESSING" for pvj in rec.price_verification_jobs)
    )
    if has_processing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Wait until active transcription, speaker diarization, or AI analysis finishes before deleting this recording.",
        )

    storage = get_storage_backend(settings)
    if rec.object_key:
        try:
            storage.delete_object(rec.object_key)
        except Exception:
            logger.exception("Failed removing deleted audio file key=%s", rec.object_key)

    rec.object_key = None
    rec.status = "DELETED"
    rec.deleted_at = utc_now()
    rec.deleted_by_user_id = admin_user.id
    rec.deletion_reason = reason.strip()[:255]

    # Remove derived transcripts, diarization outputs, analysis outputs, corrections and queued jobs
    for res in list(rec.results):
        db.delete(res)
    for dres in list(rec.diarization_results):
        db.delete(dres)
    for ares in list(rec.analysis_results):
        db.delete(ares)
    for pvres in list(rec.price_verification_results):
        db.delete(pvres)
    for rep in list(rec.unified_reports):
        db.delete(rep)
    for note in list(rec.notifications):
        db.delete(note)
    for prun in list(rec.pipeline_runs):
        if prun.overall_status in ("QUEUED", "PROCESSING", "NEEDS_ADMIN_INPUT"):
            prun.overall_status = "CANCELLED"
            prun.cancelled_at = utc_now()
    for corr in list(rec.transcript_corrections):
        db.delete(corr)
    for job in list(rec.jobs):
        if job.status == "QUEUED":
            job.status = "FAILED"
            job.error_message = "Recording deleted prior to processing."
            job.completed_at = utc_now()
    for djob in list(rec.diarization_jobs):
        if djob.status == "QUEUED":
            djob.status = "FAILED"
            djob.error_message = "Recording deleted prior to speaker analysis."
            djob.completed_at = utc_now()
    for ajob in list(rec.analysis_jobs):
        if ajob.status == "QUEUED":
            ajob.status = "FAILED"
            ajob.error_message = "Recording deleted prior to conversation analysis."
            ajob.completed_at = utc_now()
    for pvjob in list(rec.price_verification_jobs):
        if pvjob.status == "QUEUED":
            pvjob.status = "FAILED"
            pvjob.error_message = "Recording deleted prior to price verification."
            pvjob.completed_at = utc_now()

    record_audit_log(
        db,
        action="AI_AUDIO_DELETED",
        resource_type="AUDIO_RECORDING",
        company_id=admin_user.company_id,
        actor_user_id=admin_user.id,
        actor_role="ADMIN",
        resource_id=str(rec.id),
        ip_address=ip_address,
        user_agent=user_agent,
        details={"reason": rec.deletion_reason},
    )
    db.commit()
    db.refresh(rec)

    user_names = _resolve_company_user_names(
        db,
        company_id=admin_user.company_id,
        user_ids=(rec.uploaded_by_user_id, rec.employee_id),
    )
    customer_names = _resolve_company_customer_names(
        db, company_id=admin_user.company_id, customer_ids=(rec.customer_id,)
    )
    return _recording_to_summary(
        rec, user_names=user_names, customer_names=customer_names
    )


def _format_ts(seconds: float, *, srt: bool) -> str:
    ms_total = max(0, int(round(seconds * 1000)))
    hours, rem = divmod(ms_total, 3600000)
    minutes, rem = divmod(rem, 60000)
    secs, ms = divmod(rem, 1000)
    sep = "," if srt else "."
    return f"{hours:02d}:{minutes:02d}:{secs:02d}{sep}{ms:03d}"


def export_transcript_for_admin(
    db: Session,
    *,
    admin_user: User,
    recording_id: uuid.UUID,
    export_format: str,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> tuple[str, str, str]:
    rec = db.scalar(
        select(AudioRecording).where(
            AudioRecording.id == recording_id,
            AudioRecording.company_id == admin_user.company_id,
        )
    )
    if rec is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Audio recording not found.",
        )

    res = get_transcript_for_admin(
        db, admin_user=admin_user, recording_id=recording_id
    )
    fmt = (export_format or "txt").strip().lower()
    base_slug = (
        "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in rec.title)
        .strip("_")
        or f"recording_{rec.id}"
    )[:80]

    if fmt == "txt":
        lines = [
            f"BuildGuard AI — Transcript: {rec.title}",
            f"Detected Language: {res.detected_language or 'unknown'} | Model: {res.model_name} ({res.compute_type})",
            "Notice: Automated AI transcript; verify spoken details against original audio.",
            "",
        ]
        for seg in res.segments:
            lines.append(
                f"[{_format_ts(seg.start_seconds, srt=False)} -> {_format_ts(seg.end_seconds, srt=False)}] {seg.text}"
            )
        if not res.segments:
            lines.append(res.full_text or "(No speech detected)")
        payload = "\n".join(lines) + "\n"
        media_type = "text/plain; charset=utf-8"
        filename = f"{base_slug}_transcript.txt"
    elif fmt == "srt":
        blocks = []
        for idx, seg in enumerate(res.segments, start=1):
            blocks.append(
                f"{idx}\n{_format_ts(seg.start_seconds, srt=True)} --> {_format_ts(seg.end_seconds, srt=True)}\n{seg.text}\n"
            )
        payload = "\n".join(blocks)
        media_type = "application/x-subrip; charset=utf-8"
        filename = f"{base_slug}_subtitles.srt"
    elif fmt == "vtt":
        blocks = ["WEBVTT", ""]
        for seg in res.segments:
            blocks.append(
                f"{_format_ts(seg.start_seconds, srt=False)} --> {_format_ts(seg.end_seconds, srt=False)}\n{seg.text}\n"
            )
        payload = "\n".join(blocks)
        media_type = "text/vtt; charset=utf-8"
        filename = f"{base_slug}_subtitles.vtt"
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported export format. Allowed formats: txt, srt, vtt.",
        )

    record_audit_log(
        db,
        action="AI_TRANSCRIPT_EXPORTED",
        resource_type="TRANSCRIPTION_RESULT",
        company_id=admin_user.company_id,
        actor_user_id=admin_user.id,
        actor_role="ADMIN",
        resource_id=str(res.id),
        ip_address=ip_address,
        user_agent=user_agent,
        details={"format": fmt, "recording_id": str(rec.id)},
    )
    db.commit()
    return payload, media_type, filename


# ---------------------------------------------------------------------------
# Durable PostgreSQL Worker Methods
# ---------------------------------------------------------------------------


def recover_stale_jobs(db: Session, *, settings: Settings) -> int:
    """Re-queue or fail stale PROCESSING jobs whose worker heartbeat expired."""
    cutoff = utc_now() - timedelta(
        seconds=max(30, settings.transcription_stale_job_timeout_seconds)
    )
    stale_jobs = db.scalars(
        select(TranscriptionJob).where(
            TranscriptionJob.status == "PROCESSING",
            or_(
                and_(
                    TranscriptionJob.heartbeat_at.is_not(None),
                    TranscriptionJob.heartbeat_at < cutoff,
                ),
                and_(
                    TranscriptionJob.heartbeat_at.is_(None),
                    TranscriptionJob.started_at < cutoff,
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
            job.error_message = (
                "Recovered stale worker lock; automatically re-queued."
            )
        else:
            job.status = "FAILED"
            job.completed_at = utc_now()
            job.error_message = (
                "Worker processing interrupted or timed out after maximum retries."
            )
        recovered += 1

    if recovered:
        db.commit()
    return recovered


def claim_next_queued_job(
    db: Session, *, worker_id: str
) -> TranscriptionJob | None:
    """Atomically claim the oldest QUEUED job using FOR UPDATE SKIP LOCKED."""
    job = db.scalar(
        select(TranscriptionJob)
        .where(TranscriptionJob.status == "QUEUED")
        .order_by(TranscriptionJob.queued_at.asc())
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


def update_job_heartbeat(db: Session, *, job_id: uuid.UUID) -> None:
    job = db.scalar(
        select(TranscriptionJob).where(
            TranscriptionJob.id == job_id, TranscriptionJob.status == "PROCESSING"
        )
    )
    if job is not None:
        job.heartbeat_at = utc_now()
        db.commit()


def process_claimed_job(
    db: Session,
    *,
    job_id: uuid.UUID,
    settings: Settings,
    engine: TranscriptionEngineProtocol | None = None,
) -> TranscriptionJob:
    """Decode audio non-destructively, invoke local Faster-Whisper, and persist segments."""
    job = db.scalar(select(TranscriptionJob).where(TranscriptionJob.id == job_id))
    if job is None:
        raise ValueError(f"Transcription job {job_id} does not exist.")

    started_wall = time.perf_counter()
    active_engine = engine or get_default_transcription_engine()

    try:
        rec = db.scalar(
            select(AudioRecording).where(AudioRecording.id == job.audio_recording_id)
        )
        if rec is None or rec.status != "AVAILABLE" or not rec.object_key:
            raise ValueError("Source audio recording is missing or deleted.")

        storage = get_storage_backend(settings)
        source_bytes = storage.read_bytes(rec.object_key)
        ext = rec.object_key.rsplit(".", 1)[-1] if "." in rec.object_key else "bin"

        with prepare_whisper_input_wav(
            source_bytes=source_bytes, source_extension=ext
        ) as wav_path:
            output: TranscriptionInferenceOutput = active_engine.transcribe_file(
                wav_path=wav_path,
                requested_language=job.requested_language,
                settings=settings,
            )

        elapsed = round(time.perf_counter() - started_wall, 3)

        # Clean up any prior result row for the same job_id if re-run
        existing_res = db.scalar(
            select(TranscriptionResult).where(
                TranscriptionResult.transcription_job_id == job.id
            )
        )
        if existing_res is not None:
            db.delete(existing_res)
            db.flush()

        res = TranscriptionResult(
            company_id=job.company_id,
            audio_recording_id=rec.id,
            transcription_job_id=job.id,
            full_text=output.full_text,
            detected_language=output.detected_language,
            language_probability=output.language_probability,
            audio_duration_seconds=output.audio_duration_seconds or rec.duration_seconds,
            model_name=output.model_name,
            compute_type=output.compute_type,
            processing_duration_seconds=output.processing_duration_seconds or elapsed,
            vad_filter_used=output.vad_filter_used,
            segment_count=len(output.segments),
        )
        db.add(res)
        db.flush()

        for seg_data in output.segments:
            db.add(
                TranscriptionSegment(
                    company_id=job.company_id,
                    transcription_result_id=res.id,
                    sequence_index=seg_data.sequence_index,
                    start_seconds=seg_data.start_seconds,
                    end_seconds=seg_data.end_seconds,
                    text=seg_data.text,
                    avg_logprob=seg_data.avg_logprob,
                    no_speech_prob=seg_data.no_speech_prob,
                    compression_ratio=seg_data.compression_ratio,
                    words_json=seg_data.words_json,
                )
            )

        job.status = "COMPLETED"
        job.completed_at = utc_now()
        job.heartbeat_at = job.completed_at
        job.processing_duration_seconds = elapsed
        job.error_message = None

        mark_analyses_stale_for_recording(
            db,
            recording_id=rec.id,
            company_id=job.company_id,
            reason="New Whisper transcription generated; re-analyze conversation to reflect updated transcript.",
        )
        mark_price_verifications_stale_for_recording(
            db,
            recording_id=rec.id,
            company_id=job.company_id,
            reason="New Whisper transcription generated; re-run price verification.",
        )
        from app.modules.transcription.pipeline_service import (
            mark_pipelines_and_reports_stale_for_recording,
            on_stage_job_transition,
        )

        mark_pipelines_and_reports_stale_for_recording(
            db,
            recording_id=rec.id,
            company_id=job.company_id,
            reason="New Whisper transcription generated; re-run AI pipeline or regenerate report.",
        )

        record_audit_log(
            db,
            action="AI_TRANSCRIPTION_COMPLETED",
            resource_type="TRANSCRIPTION_JOB",
            company_id=job.company_id,
            actor_user_id=job.requested_by_user_id,
            actor_role="SYSTEM",
            resource_id=str(job.id),
            details={
                "recording_id": str(rec.id),
                "detected_language": res.detected_language,
                "segment_count": res.segment_count,
                "processing_duration_seconds": elapsed,
            },
        )
        db.commit()
        on_stage_job_transition(
            db,
            recording_id=rec.id,
            stage_name="TRANSCRIPTION",
            job_id=job.id,
            job_status="COMPLETED",
            settings=settings,
        )
    except Exception as exc:
        db.rollback()
        err_msg = _sanitize_error_message(exc)
        logger.exception("Transcription job %s failed cleanly: %s", job_id, err_msg)
        failed_job = db.scalar(
            select(TranscriptionJob).where(TranscriptionJob.id == job_id)
        )
        if failed_job is not None:
            failed_job.status = "FAILED"
            failed_job.completed_at = utc_now()
            failed_job.heartbeat_at = failed_job.completed_at
            failed_job.processing_duration_seconds = round(
                time.perf_counter() - started_wall, 3
            )
            failed_job.error_message = err_msg
            record_audit_log(
                db,
                action="AI_TRANSCRIPTION_FAILED",
                resource_type="TRANSCRIPTION_JOB",
                company_id=failed_job.company_id,
                actor_user_id=failed_job.requested_by_user_id,
                actor_role="SYSTEM",
                resource_id=str(failed_job.id),
                details={"error": err_msg[:200]},
            )
            db.commit()
            from app.modules.transcription.pipeline_service import (
                on_stage_job_transition,
            )

            on_stage_job_transition(
                db,
                recording_id=failed_job.audio_recording_id,
                stage_name="TRANSCRIPTION",
                job_id=failed_job.id,
                job_status="FAILED",
                error_message=err_msg,
                settings=settings,
            )
            db.refresh(failed_job)
            return failed_job
        raise

    db.refresh(job)
    return job


def run_worker_iteration(
    db: Session,
    *,
    worker_id: str,
    settings: Settings,
    engine: TranscriptionEngineProtocol | None = None,
) -> TranscriptionJob | None:
    """Execute stale recovery then claim and process at most one queued job."""
    recover_stale_jobs(db, settings=settings)
    job = claim_next_queued_job(db, worker_id=worker_id)
    if job is None:
        return None
    return process_claimed_job(db, job_id=job.id, settings=settings, engine=engine)
