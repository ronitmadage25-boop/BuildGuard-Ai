"""Phase 6.3 durable Qwen3 conversation analysis service, transcript corrections & admin review."""

from __future__ import annotations

import logging
import time
import uuid
from datetime import timedelta

from fastapi import HTTPException, status
from sqlalchemy import and_, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.config import Settings
from app.modules.audit.service import record_audit_log
from app.modules.identity.models import User
from app.modules.transcription.analysis_engine import (
    ConversationAnalysisEngineProtocol,
    get_default_analysis_engine,
)
from app.modules.transcription.analysis_rules import extract_rule_candidates
from app.modules.transcription.analysis_schemas import (
    ConversationAnalysisFindingResponse,
    ConversationAnalysisJobResponse,
    ConversationAnalysisResultResponse,
    FindingReviewUpdateRequest,
    OllamaHealthResponse,
    RecordingAnalysisWorkspaceResponse,
    TranscriptCorrectionCreateRequest,
    TranscriptCorrectionResponse,
)
from app.modules.transcription.models import (
    AudioRecording,
    ConversationAnalysisFinding,
    ConversationAnalysisJob,
    ConversationAnalysisResult,
    SpeakerDiarizationResult,
    TranscriptCorrection,
    TranscriptionResult,
    utc_now,
)
from app.modules.transcription.transcript_quality import (
    AnalysisInputSegment,
    validate_transcript_quality,
)

logger = logging.getLogger(__name__)


def _sanitize_error_message(exc: Exception) -> str:
    raw = str(exc).strip() or exc.__class__.__name__
    cleaned = " ".join(raw.split())
    return cleaned[:950]


def _job_to_schema(job: ConversationAnalysisJob) -> ConversationAnalysisJobResponse:
    return ConversationAnalysisJobResponse(
        id=job.id,
        company_id=job.company_id,
        audio_recording_id=job.audio_recording_id,
        transcription_result_id=job.transcription_result_id,
        diarization_result_id=job.diarization_result_id,
        requested_by_user_id=job.requested_by_user_id,
        status=job.status,
        attempt_number=job.attempt_number,
        max_attempts=job.max_attempts,
        worker_id=job.worker_id,
        model_name=job.model_name,
        rule_version=job.rule_version,
        prompt_version=job.prompt_version,
        error_message=job.error_message,
        queued_at=job.queued_at,
        started_at=job.started_at,
        heartbeat_at=job.heartbeat_at,
        completed_at=job.completed_at,
        processing_duration_seconds=job.processing_duration_seconds,
        created_at=job.created_at,
        updated_at=job.updated_at,
    )


def _correction_to_schema(c: TranscriptCorrection) -> TranscriptCorrectionResponse:
    return TranscriptCorrectionResponse(
        id=c.id,
        audio_recording_id=c.audio_recording_id,
        transcription_result_id=c.transcription_result_id,
        source_transcription_segment_id=c.source_transcription_segment_id,
        segment_index=c.segment_index,
        original_text_snapshot=c.original_text_snapshot,
        corrected_text=c.corrected_text,
        correction_reason=c.correction_reason,
        is_active=c.is_active,
        corrected_by_user_id=c.corrected_by_user_id,
        created_at=c.created_at,
    )


def _finding_to_schema(
    f: ConversationAnalysisFinding,
) -> ConversationAnalysisFindingResponse:
    return ConversationAnalysisFindingResponse(
        id=f.id,
        analysis_result_id=f.analysis_result_id,
        audio_recording_id=f.audio_recording_id,
        category=f.category,  # type: ignore[arg-type]
        review_priority=f.review_priority,  # type: ignore[arg-type]
        detection_source=f.detection_source,  # type: ignore[arg-type]
        evidence_segment_ids=list(f.evidence_segment_ids_json or []),
        evidence_segment_indices=list(f.evidence_segment_indices_json or []),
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
        review_status=f.review_status,  # type: ignore[arg-type]
        reviewed_by_user_id=f.reviewed_by_user_id,
        reviewed_at=f.reviewed_at,
        admin_review_notes=f.admin_review_notes,
        created_at=f.created_at,
        updated_at=f.updated_at,
    )


def _evaluate_dynamic_staleness(
    db: Session,
    *,
    res: ConversationAnalysisResult,
    latest_tx: TranscriptionResult | None,
    latest_diar: SpeakerDiarizationResult | None,
    corrections: list[TranscriptCorrection],
) -> tuple[bool, str | None]:
    if res.is_stale:
        return True, res.stale_reason or "Upstream transcript, speaker role, or correction changed."
    if latest_tx is not None and res.transcription_result_id != latest_tx.id:
        return True, "A newer transcript revision exists; re-analyze to include updated wording."
    if latest_diar is not None and res.diarization_result_id != latest_diar.id:
        return True, "Speaker diarization was updated after this analysis completed."
    if latest_diar is not None:
        for spk in latest_diar.speakers:
            if spk.role_confirmed_at and spk.role_confirmed_at > res.created_at:
                return True, "Verified speaker roles changed after analysis; re-analyze to update speaker attribution."
    for corr in corrections:
        if corr.is_active and corr.created_at > res.created_at:
            return True, "Verified transcript correction added after this analysis; re-analyze to apply."
    return False, None


def _result_to_schema(
    res: ConversationAnalysisResult,
    *,
    is_stale: bool,
    stale_reason: str | None,
) -> ConversationAnalysisResultResponse:
    return ConversationAnalysisResultResponse(
        id=res.id,
        company_id=res.company_id,
        audio_recording_id=res.audio_recording_id,
        analysis_job_id=res.analysis_job_id,
        transcription_result_id=res.transcription_result_id,
        diarization_result_id=res.diarization_result_id,
        customer_id=res.customer_id,
        employee_id=res.employee_id,
        model_name=res.model_name,
        model_version=res.model_version,
        rule_version=res.rule_version,
        prompt_version=res.prompt_version,
        processing_duration_seconds=res.processing_duration_seconds,
        analysis_status=res.analysis_status,  # type: ignore[arg-type]
        overall_priority=res.overall_priority,  # type: ignore[arg-type]
        analyzed_segment_count=res.analyzed_segment_count,
        total_segment_count=res.total_segment_count,
        coverage_ratio=res.coverage_ratio,
        chunk_count=res.chunk_count,
        rejected_ungrounded_count=res.rejected_ungrounded_count,
        conversation_overview=res.conversation_overview,
        discussed_requirements=list(res.discussed_requirements_json or []),
        mentioned_amounts=list(res.mentioned_amounts_json or []),
        discussed_properties=list(res.discussed_properties_json or []),
        commitments=list(res.commitments_json or []),
        quality_warnings=list(res.quality_warnings_json or []),
        limitations=list(res.limitations_json or []),
        additional_speaker_notice=res.additional_speaker_notice,
        prompt_injection_detected=res.prompt_injection_detected,
        is_stale=is_stale,
        stale_reason=stale_reason,
        created_at=res.created_at,
        updated_at=res.updated_at,
        findings=[_finding_to_schema(f) for f in res.findings],
    )


def mark_analyses_stale_for_recording(
    db: Session,
    *,
    recording_id: uuid.UUID,
    company_id: uuid.UUID,
    reason: str,
) -> None:
    """Flag existing conversation analyses stale when transcripts, diarization, or speaker roles change."""
    rows = db.scalars(
        select(ConversationAnalysisResult).where(
            ConversationAnalysisResult.audio_recording_id == recording_id,
            ConversationAnalysisResult.company_id == company_id,
            ConversationAnalysisResult.is_stale.is_(False),
        )
    ).all()
    for row in rows:
        row.is_stale = True
        row.stale_reason = reason[:255]


def check_ollama_health_for_admin(
    *,
    settings: Settings,
    engine: ConversationAnalysisEngineProtocol | None = None,
) -> OllamaHealthResponse:
    if not settings.ai_analysis_enabled:
        return OllamaHealthResponse(
            ai_analysis_enabled=False,
            reachable=False,
            model_available=False,
            model_name=settings.ollama_model,
            error="AI conversation analysis is disabled via AI_ANALYSIS_ENABLED.",
        )
    active = engine or get_default_analysis_engine()
    status_obj = active.check_ready(settings)
    return OllamaHealthResponse(
        ai_analysis_enabled=True,
        reachable=status_obj.reachable,
        model_available=status_obj.model_available,
        model_name=status_obj.model_name,
        ollama_version=status_obj.version,
        model_digest=status_obj.model_digest,
        parameter_size=status_obj.parameter_size,
        quantization_level=status_obj.quantization_level,
        loaded_in_memory=status_obj.loaded_in_memory,
        license_summary=status_obj.license_summary,
        error=status_obj.error,
    )


def add_transcript_correction_for_admin(
    db: Session,
    *,
    admin_user: User,
    recording_id: uuid.UUID,
    payload: TranscriptCorrectionCreateRequest,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> TranscriptCorrectionResponse:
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

    latest_tx = db.scalar(
        select(TranscriptionResult)
        .options(selectinload(TranscriptionResult.segments))
        .where(
            TranscriptionResult.audio_recording_id == recording_id,
            TranscriptionResult.company_id == admin_user.company_id,
        )
        .order_by(TranscriptionResult.created_at.desc())
        .limit(1)
    )
    if latest_tx is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="No completed transcript exists yet to attach a correction.",
        )

    matched_seg = None
    if payload.source_transcription_segment_id is not None:
        matched_seg = next(
            (s for s in latest_tx.segments if s.id == payload.source_transcription_segment_id),
            None,
        )
    if matched_seg is None:
        matched_seg = next(
            (s for s in latest_tx.segments if s.sequence_index == payload.segment_index),
            None,
        )
    if matched_seg is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Specified transcript segment index was not found on latest transcript.",
        )

    # Supersede any prior active correction for the same segment cleanly while keeping history
    prior_active = db.scalars(
        select(TranscriptCorrection).where(
            TranscriptCorrection.transcription_result_id == latest_tx.id,
            TranscriptCorrection.segment_index == matched_seg.sequence_index,
            TranscriptCorrection.is_active.is_(True),
        )
    ).all()
    for p in prior_active:
        p.is_active = False

    corr = TranscriptCorrection(
        company_id=admin_user.company_id,
        audio_recording_id=recording_id,
        transcription_result_id=latest_tx.id,
        source_transcription_segment_id=matched_seg.id,
        segment_index=matched_seg.sequence_index,
        original_text_snapshot=matched_seg.text,
        corrected_text=payload.corrected_text.strip(),
        correction_reason=(payload.correction_reason or "").strip() or None,
        is_active=True,
        corrected_by_user_id=admin_user.id,
    )
    db.add(corr)
    db.flush()

    mark_analyses_stale_for_recording(
        db,
        recording_id=recording_id,
        company_id=admin_user.company_id,
        reason="Administrator added verified transcript correction.",
    )
    from app.modules.transcription.price_verification_service import (
        mark_price_verifications_stale_for_recording,
    )

    mark_price_verifications_stale_for_recording(
        db,
        recording_id=recording_id,
        company_id=admin_user.company_id,
        reason="Verified transcript correction added; re-run price verification.",
    )
    from app.modules.transcription.pipeline_service import (
        mark_pipelines_and_reports_stale_for_recording,
    )

    mark_pipelines_and_reports_stale_for_recording(
        db,
        recording_id=recording_id,
        company_id=admin_user.company_id,
        reason="Verified transcript correction added; re-run AI pipeline or regenerate report.",
    )
    record_audit_log(
        db,
        action="AI_TRANSCRIPT_CORRECTION_ADDED",
        resource_type="TRANSCRIPT_CORRECTION",
        company_id=admin_user.company_id,
        actor_user_id=admin_user.id,
        actor_role="ADMIN",
        resource_id=str(corr.id),
        ip_address=ip_address,
        user_agent=user_agent,
        details={
            "recording_id": str(recording_id),
            "segment_index": matched_seg.sequence_index,
        },
    )
    db.commit()
    db.refresh(corr)
    return _correction_to_schema(corr)


def list_transcript_corrections_for_admin(
    db: Session, *, admin_user: User, recording_id: uuid.UUID
) -> list[TranscriptCorrectionResponse]:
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

    rows = db.scalars(
        select(TranscriptCorrection)
        .where(
            TranscriptCorrection.audio_recording_id == recording_id,
            TranscriptCorrection.company_id == admin_user.company_id,
        )
        .order_by(TranscriptCorrection.created_at.desc())
    ).all()
    return [_correction_to_schema(r) for r in rows]


def enqueue_analysis_job_for_admin(
    db: Session,
    *,
    admin_user: User,
    recording_id: uuid.UUID,
    settings: Settings,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> ConversationAnalysisJobResponse:
    if not settings.ai_analysis_enabled:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Local AI conversation analysis is disabled in server configuration.",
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
    if rec.status != "AVAILABLE":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Audio recording is deleted or unavailable.",
        )

    latest_tx = db.scalar(
        select(TranscriptionResult)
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
            detail="Complete Faster-Whisper transcription before starting conversation analysis.",
        )

    latest_diar = db.scalar(
        select(SpeakerDiarizationResult)
        .where(
            SpeakerDiarizationResult.audio_recording_id == rec.id,
            SpeakerDiarizationResult.company_id == admin_user.company_id,
        )
        .order_by(SpeakerDiarizationResult.created_at.desc())
        .limit(1)
    )

    active = db.scalar(
        select(ConversationAnalysisJob).where(
            ConversationAnalysisJob.audio_recording_id == rec.id,
            ConversationAnalysisJob.status.in_(("QUEUED", "PROCESSING")),
        )
    )
    if active is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Conversation analysis is already {active.status.lower()} for this recording.",
        )

    try:
        job = ConversationAnalysisJob(
            company_id=admin_user.company_id,
            audio_recording_id=rec.id,
            transcription_result_id=latest_tx.id,
            diarization_result_id=latest_diar.id if latest_diar else None,
            requested_by_user_id=admin_user.id,
            status="QUEUED",
            attempt_number=1,
            max_attempts=max(1, settings.analysis_max_retries),
            model_name=settings.ollama_model,
            rule_version=settings.analysis_rule_version,
            prompt_version=settings.analysis_prompt_version,
            queued_at=utc_now(),
        )
        db.add(job)
        db.flush()

        record_audit_log(
            db,
            action="AI_ANALYSIS_QUEUED",
            resource_type="CONVERSATION_ANALYSIS_JOB",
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
            detail="Another conversation analysis job is already active for this recording.",
        ) from exc

    db.refresh(job)
    return _job_to_schema(job)


def get_analysis_job_status_for_admin(
    db: Session, *, admin_user: User, job_id: uuid.UUID
) -> ConversationAnalysisJobResponse:
    job = db.scalar(
        select(ConversationAnalysisJob).where(
            ConversationAnalysisJob.id == job_id,
            ConversationAnalysisJob.company_id == admin_user.company_id,
        )
    )
    if job is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation analysis job not found.",
        )
    return _job_to_schema(job)


def retry_analysis_job_for_admin(
    db: Session,
    *,
    admin_user: User,
    job_id: uuid.UUID,
    settings: Settings,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> ConversationAnalysisJobResponse:
    job = db.scalar(
        select(ConversationAnalysisJob).where(
            ConversationAnalysisJob.id == job_id,
            ConversationAnalysisJob.company_id == admin_user.company_id,
        )
    )
    if job is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation analysis job not found.",
        )
    if job.status in ("QUEUED", "PROCESSING"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Analysis job is currently {job.status.lower()} and cannot be retried.",
        )
    if job.status == "COMPLETED":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Completed job already succeeded; run a fresh analysis on the recording instead.",
        )

    rec = db.scalar(
        select(AudioRecording).where(
            AudioRecording.id == job.audio_recording_id,
            AudioRecording.company_id == admin_user.company_id,
        )
    )
    if rec is None or rec.status != "AVAILABLE":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Associated audio recording is deleted or unavailable.",
        )

    other_active = db.scalar(
        select(ConversationAnalysisJob).where(
            ConversationAnalysisJob.audio_recording_id == rec.id,
            ConversationAnalysisJob.status.in_(("QUEUED", "PROCESSING")),
        )
    )
    if other_active is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Another analysis job is already active for this recording.",
        )

    latest_tx = db.scalar(
        select(TranscriptionResult.id)
        .where(
            TranscriptionResult.audio_recording_id == rec.id,
            TranscriptionResult.company_id == admin_user.company_id,
        )
        .order_by(TranscriptionResult.created_at.desc())
        .limit(1)
    )
    latest_diar = db.scalar(
        select(SpeakerDiarizationResult.id)
        .where(
            SpeakerDiarizationResult.audio_recording_id == rec.id,
            SpeakerDiarizationResult.company_id == admin_user.company_id,
        )
        .order_by(SpeakerDiarizationResult.created_at.desc())
        .limit(1)
    )

    job.transcription_result_id = latest_tx
    job.diarization_result_id = latest_diar
    job.model_name = settings.ollama_model
    job.rule_version = settings.analysis_rule_version
    job.prompt_version = settings.analysis_prompt_version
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
        action="AI_ANALYSIS_RETRIED",
        resource_type="CONVERSATION_ANALYSIS_JOB",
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


def get_recording_analysis_workspace_for_admin(
    db: Session,
    *,
    admin_user: User,
    recording_id: uuid.UUID,
    settings: Settings,
    engine: ConversationAnalysisEngineProtocol | None = None,
) -> RecordingAnalysisWorkspaceResponse:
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

    latest_job = db.scalar(
        select(ConversationAnalysisJob)
        .where(
            ConversationAnalysisJob.audio_recording_id == recording_id,
            ConversationAnalysisJob.company_id == admin_user.company_id,
        )
        .order_by(ConversationAnalysisJob.created_at.desc())
        .limit(1)
    )
    latest_result = db.scalar(
        select(ConversationAnalysisResult)
        .options(selectinload(ConversationAnalysisResult.findings))
        .where(
            ConversationAnalysisResult.audio_recording_id == recording_id,
            ConversationAnalysisResult.company_id == admin_user.company_id,
        )
        .order_by(ConversationAnalysisResult.created_at.desc())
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
    corrections = db.scalars(
        select(TranscriptCorrection)
        .where(
            TranscriptCorrection.audio_recording_id == recording_id,
            TranscriptCorrection.company_id == admin_user.company_id,
        )
        .order_by(TranscriptCorrection.created_at.desc())
    ).all()

    ollama_health = check_ollama_health_for_admin(settings=settings, engine=engine)
    is_stale = False
    stale_reason = None
    result_schema = None
    if latest_result is not None:
        is_stale, stale_reason = _evaluate_dynamic_staleness(
            db,
            res=latest_result,
            latest_tx=latest_tx,
            latest_diar=latest_diar,
            corrections=list(corrections),
        )
        result_schema = _result_to_schema(
            latest_result, is_stale=is_stale, stale_reason=stale_reason
        )

    computed_status = latest_job.status if latest_job else "NOT_STARTED"
    return RecordingAnalysisWorkspaceResponse(
        audio_recording_id=recording_id,
        ai_analysis_enabled=settings.ai_analysis_enabled,
        ollama_status=ollama_health,
        status=computed_status,  # type: ignore[arg-type]
        is_stale=is_stale,
        stale_reason=stale_reason,
        latest_job=_job_to_schema(latest_job) if latest_job else None,
        latest_result=result_schema,
        corrections=[_correction_to_schema(c) for c in corrections],
    )


def review_analysis_finding_for_admin(
    db: Session,
    *,
    admin_user: User,
    recording_id: uuid.UUID,
    finding_id: uuid.UUID,
    payload: FindingReviewUpdateRequest,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> ConversationAnalysisFindingResponse:
    finding = db.scalar(
        select(ConversationAnalysisFinding).where(
            ConversationAnalysisFinding.id == finding_id,
            ConversationAnalysisFinding.audio_recording_id == recording_id,
            ConversationAnalysisFinding.company_id == admin_user.company_id,
        )
    )
    if finding is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Analysis finding not found for this recording.",
        )

    finding.review_status = payload.review_status
    finding.admin_review_notes = (payload.admin_review_notes or "").strip() or None
    finding.reviewed_by_user_id = admin_user.id
    finding.reviewed_at = utc_now()

    record_audit_log(
        db,
        action="AI_ANALYSIS_FINDING_REVIEWED",
        resource_type="CONVERSATION_ANALYSIS_FINDING",
        company_id=admin_user.company_id,
        actor_user_id=admin_user.id,
        actor_role="ADMIN",
        resource_id=str(finding.id),
        ip_address=ip_address,
        user_agent=user_agent,
        details={
            "recording_id": str(recording_id),
            "category": finding.category,
            "review_status": finding.review_status,
            "has_notes": bool(finding.admin_review_notes),
        },
    )
    db.commit()
    db.refresh(finding)
    return _finding_to_schema(finding)


# ---------------------------------------------------------------------------
# Durable PostgreSQL Worker Methods
# ---------------------------------------------------------------------------


def recover_stale_analysis_jobs(db: Session, *, settings: Settings) -> int:
    cutoff = utc_now() - timedelta(
        seconds=max(30, settings.analysis_stale_job_timeout_seconds)
    )
    stale_jobs = db.scalars(
        select(ConversationAnalysisJob).where(
            ConversationAnalysisJob.status == "PROCESSING",
            or_(
                and_(
                    ConversationAnalysisJob.heartbeat_at.is_not(None),
                    ConversationAnalysisJob.heartbeat_at < cutoff,
                ),
                and_(
                    ConversationAnalysisJob.heartbeat_at.is_(None),
                    ConversationAnalysisJob.started_at < cutoff,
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
                "Recovered stale analysis worker lock; automatically re-queued."
            )
        else:
            job.status = "FAILED"
            job.completed_at = utc_now()
            job.error_message = (
                "Conversation analysis timed out or stopped after maximum retries."
            )
        recovered += 1

    if recovered:
        db.commit()
    return recovered


def claim_next_queued_analysis_job(
    db: Session, *, worker_id: str
) -> ConversationAnalysisJob | None:
    job = db.scalar(
        select(ConversationAnalysisJob)
        .where(ConversationAnalysisJob.status == "QUEUED")
        .order_by(ConversationAnalysisJob.queued_at.asc())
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


def update_analysis_job_heartbeat(db: Session, *, job_id: uuid.UUID) -> None:
    job = db.scalar(
        select(ConversationAnalysisJob).where(
            ConversationAnalysisJob.id == job_id,
            ConversationAnalysisJob.status == "PROCESSING",
        )
    )
    if job is not None:
        job.heartbeat_at = utc_now()
        db.commit()


def _assemble_analysis_input_segments(
    db: Session,
    *,
    rec: AudioRecording,
    latest_tx: TranscriptionResult,
    latest_diar: SpeakerDiarizationResult | None,
) -> list[AnalysisInputSegment]:
    source_segs_by_id = {s.id: s for s in latest_tx.segments}
    source_segs_by_idx = {s.sequence_index: s for s in latest_tx.segments}

    active_corrections = db.scalars(
        select(TranscriptCorrection).where(
            TranscriptCorrection.audio_recording_id == rec.id,
            TranscriptCorrection.transcription_result_id == latest_tx.id,
            TranscriptCorrection.is_active.is_(True),
        )
    ).all()
    corr_by_seg_id = {
        c.source_transcription_segment_id: c
        for c in active_corrections
        if c.source_transcription_segment_id is not None
    }
    corr_by_idx = {c.segment_index: c for c in active_corrections}

    inputs: list[AnalysisInputSegment] = []

    if (
        latest_diar is not None
        and latest_diar.transcription_result_id == latest_tx.id
        and latest_diar.attributed_segments
    ):
        speakers_by_label = {s.speaker_label: s for s in latest_diar.speakers}
        for attr in latest_diar.attributed_segments:
            src = (
                source_segs_by_id.get(attr.source_transcription_segment_id)
                if attr.source_transcription_segment_id
                else None
            )
            spk = speakers_by_label.get(attr.speaker_label)
            corr = (
                corr_by_seg_id.get(attr.source_transcription_segment_id)
                if attr.source_transcription_segment_id
                else None
            ) or corr_by_idx.get(attr.sequence_index)
            eff_text = (
                corr.corrected_text
                if (corr and not attr.split_from_word_timestamps)
                else attr.text
            )
            inputs.append(
                AnalysisInputSegment(
                    segment_index=attr.sequence_index,
                    source_segment_id=attr.source_transcription_segment_id,
                    speaker_attributed_segment_id=attr.id,
                    start_seconds=attr.start_seconds,
                    end_seconds=attr.end_seconds,
                    speaker_label=attr.speaker_label,
                    verified_speaker_role=spk.assigned_role
                    if spk and spk.assigned_role != "UNKNOWN"
                    else None,
                    speaker_display_name=spk.display_name if spk else None,
                    attribution_status=attr.attribution_status,
                    text=eff_text,
                    original_text=attr.text,
                    has_admin_correction=bool(corr and not attr.split_from_word_timestamps),
                    avg_logprob=src.avg_logprob if src else None,
                    no_speech_prob=src.no_speech_prob if src else None,
                    compression_ratio=src.compression_ratio if src else None,
                    overlap_detected=attr.overlap_detected,
                )
            )
        return inputs

    # Fallback when recording has completed Phase 6.1 transcript but no diarization yet
    for seq_idx in sorted(source_segs_by_idx):
        src = source_segs_by_idx[seq_idx]
        corr = corr_by_seg_id.get(src.id) or corr_by_idx.get(src.sequence_index)
        inputs.append(
            AnalysisInputSegment(
                segment_index=src.sequence_index,
                source_segment_id=src.id,
                speaker_attributed_segment_id=None,
                start_seconds=src.start_seconds,
                end_seconds=src.end_seconds,
                speaker_label="UNDIARIZED",
                verified_speaker_role=None,
                speaker_display_name=None,
                attribution_status="UNDIARIZED",
                text=corr.corrected_text if corr else src.text,
                original_text=src.text,
                has_admin_correction=bool(corr),
                avg_logprob=src.avg_logprob,
                no_speech_prob=src.no_speech_prob,
                compression_ratio=src.compression_ratio,
                overlap_detected=False,
            )
        )
    return inputs


def process_claimed_analysis_job(
    db: Session,
    *,
    job_id: uuid.UUID,
    settings: Settings,
    engine: ConversationAnalysisEngineProtocol | None = None,
) -> ConversationAnalysisJob:
    job = db.scalar(
        select(ConversationAnalysisJob).where(ConversationAnalysisJob.id == job_id)
    )
    if job is None:
        raise ValueError(f"Conversation analysis job {job_id} does not exist.")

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
            raise ValueError("No completed transcript is available for analysis.")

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

        input_segments = _assemble_analysis_input_segments(
            db, rec=rec, latest_tx=latest_tx, latest_diar=latest_diar
        )
        quality_report = validate_transcript_quality(input_segments)
        rule_candidates, injection_detected = extract_rule_candidates(input_segments)

        output = active_engine.analyze_conversation(
            segments=input_segments,
            quality_report=quality_report,
            rule_candidates=rule_candidates,
            prompt_injection_detected=injection_detected,
            additional_speaker_detected=bool(
                latest_diar and latest_diar.possible_additional_speaker
            ),
            detected_speaker_count=latest_diar.detected_speaker_count
            if latest_diar
            else None,
            settings=settings,
        )

        existing = db.scalar(
            select(ConversationAnalysisResult).where(
                ConversationAnalysisResult.analysis_job_id == job.id
            )
        )
        if existing is not None:
            db.delete(existing)
            db.flush()

        elapsed = round(time.perf_counter() - started_wall, 3)

        res = ConversationAnalysisResult(
            company_id=job.company_id,
            audio_recording_id=rec.id,
            analysis_job_id=job.id,
            transcription_result_id=latest_tx.id,
            diarization_result_id=latest_diar.id if latest_diar else None,
            customer_id=rec.customer_id,
            employee_id=rec.employee_id,
            model_name=output.model_name,
            model_version=output.model_version,
            rule_version=output.rule_version,
            prompt_version=output.prompt_version,
            processing_duration_seconds=output.processing_duration_seconds or elapsed,
            analysis_status=output.analysis_status,
            overall_priority=output.overall_priority,
            analyzed_segment_count=output.analyzed_segment_count,
            total_segment_count=output.total_segment_count,
            coverage_ratio=output.coverage_ratio,
            chunk_count=output.chunk_count,
            rejected_ungrounded_count=output.rejected_ungrounded_count,
            conversation_overview=output.conversation_overview,
            discussed_requirements_json=output.discussed_requirements,
            mentioned_amounts_json=output.mentioned_amounts,
            discussed_properties_json=output.discussed_properties,
            commitments_json=output.commitments,
            quality_warnings_json=output.quality_warnings,
            limitations_json=output.limitations,
            additional_speaker_notice=bool(
                latest_diar and latest_diar.possible_additional_speaker
            ),
            prompt_injection_detected=output.prompt_injection_detected,
            is_stale=False,
        )
        db.add(res)
        db.flush()

        for f in output.findings:
            db.add(
                ConversationAnalysisFinding(
                    company_id=job.company_id,
                    analysis_result_id=res.id,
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

        job.transcription_result_id = latest_tx.id
        job.diarization_result_id = latest_diar.id if latest_diar else None
        job.status = "COMPLETED"
        job.completed_at = utc_now()
        job.heartbeat_at = job.completed_at
        job.processing_duration_seconds = elapsed
        job.error_message = None

        from app.modules.transcription.price_verification_service import (
            mark_price_verifications_stale_for_recording,
        )

        mark_price_verifications_stale_for_recording(
            db,
            recording_id=rec.id,
            company_id=job.company_id,
            reason="New Phase 6.3 contextual analysis completed; re-run price verification.",
        )
        from app.modules.transcription.pipeline_service import (
            mark_pipelines_and_reports_stale_for_recording,
            on_stage_job_transition,
        )

        mark_pipelines_and_reports_stale_for_recording(
            db,
            recording_id=rec.id,
            company_id=job.company_id,
            reason="New contextual conversation analysis completed; re-run price verification/report.",
        )

        record_audit_log(
            db,
            action="AI_ANALYSIS_COMPLETED",
            resource_type="CONVERSATION_ANALYSIS_JOB",
            company_id=job.company_id,
            actor_user_id=job.requested_by_user_id,
            actor_role="SYSTEM",
            resource_id=str(job.id),
            details={
                "recording_id": str(rec.id),
                "analysis_status": res.analysis_status,
                "overall_priority": res.overall_priority,
                "findings_count": len(output.findings),
                "rejected_ungrounded": output.rejected_ungrounded_count,
                "processing_duration_seconds": elapsed,
            },
        )
        db.commit()
        on_stage_job_transition(
            db,
            recording_id=rec.id,
            stage_name="CONVERSATION_ANALYSIS",
            job_id=job.id,
            job_status="COMPLETED",
            settings=settings,
        )
    except Exception as exc:
        db.rollback()
        err_msg = _sanitize_error_message(exc)
        logger.exception("Conversation analysis job %s failed cleanly: %s", job_id, err_msg)
        failed = db.scalar(
            select(ConversationAnalysisJob).where(ConversationAnalysisJob.id == job_id)
        )
        if failed is not None:
            failed.status = "FAILED"
            failed.completed_at = utc_now()
            failed.heartbeat_at = failed.completed_at
            failed.processing_duration_seconds = round(
                time.perf_counter() - started_wall, 3
            )
            failed.error_message = err_msg
            record_audit_log(
                db,
                action="AI_ANALYSIS_FAILED",
                resource_type="CONVERSATION_ANALYSIS_JOB",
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
                stage_name="CONVERSATION_ANALYSIS",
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


def run_analysis_worker_iteration(
    db: Session,
    *,
    worker_id: str,
    settings: Settings,
    engine: ConversationAnalysisEngineProtocol | None = None,
) -> ConversationAnalysisJob | None:
    recover_stale_analysis_jobs(db, settings=settings)
    job = claim_next_queued_analysis_job(db, worker_id=worker_id)
    if job is None:
        return None
    return process_claimed_analysis_job(
        db, job_id=job.id, settings=settings, engine=engine
    )
