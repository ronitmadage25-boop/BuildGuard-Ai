"""Phase 6.2 durable speaker diarization queue, alignment persistence, role attribution & export service."""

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
from app.core.storage import get_storage_backend
from app.modules.audit.service import record_audit_log
from app.modules.identity.models import User
from app.modules.transcription.alignment import (
    RawDiarizationInterval,
    SourceTranscriptSegmentInput,
    align_transcript_to_speakers,
    compute_overlapping_windows,
    compute_speaker_statistics,
    enrich_intervals_with_overlaps,
)
from app.modules.transcription.audio_pipeline import decode_audio_to_mono_16k_float32
from app.modules.transcription.diarization_engine import (
    DiarizationEngineProtocol,
    get_default_diarization_engine,
)
from app.modules.transcription.diarization_schemas import (
    DetectedSpeakerResponse,
    DiarizationStartRequest,
    RecordingDiarizationWorkspaceResponse,
    SpeakerAttributedSegmentResponse,
    SpeakerAttributionUpdateRequest,
    SpeakerDiarizationJobResponse,
    SpeakerDiarizationResultResponse,
    SpeakerIntervalResponse,
)
from app.modules.transcription.models import (
    AudioRecording,
    DetectedSpeaker,
    SpeakerAttributedSegment,
    SpeakerDiarizationJob,
    SpeakerDiarizationResult,
    SpeakerInterval,
    TranscriptionResult,
    utc_now,
)

logger = logging.getLogger(__name__)


def _sanitize_error_message(exc: Exception) -> str:
    raw = str(exc).strip() or exc.__class__.__name__
    cleaned = " ".join(raw.split())
    return cleaned[:950]


def _job_to_schema(job: SpeakerDiarizationJob) -> SpeakerDiarizationJobResponse:
    return SpeakerDiarizationJobResponse(
        id=job.id,
        company_id=job.company_id,
        audio_recording_id=job.audio_recording_id,
        transcription_result_id=job.transcription_result_id,
        requested_by_user_id=job.requested_by_user_id,
        status=job.status,
        attempt_number=job.attempt_number,
        max_attempts=job.max_attempts,
        worker_id=job.worker_id,
        model_name=job.model_name,
        device=job.device,
        auto_speaker_count=job.auto_speaker_count,
        expected_speakers=job.expected_speakers,
        min_speakers=job.min_speakers,
        max_speakers=job.max_speakers,
        error_message=job.error_message,
        queued_at=job.queued_at,
        started_at=job.started_at,
        heartbeat_at=job.heartbeat_at,
        completed_at=job.completed_at,
        processing_duration_seconds=job.processing_duration_seconds,
        created_at=job.created_at,
        updated_at=job.updated_at,
    )


def _speaker_to_schema(spk: DetectedSpeaker) -> DetectedSpeakerResponse:
    return DetectedSpeakerResponse(
        id=spk.id,
        diarization_result_id=spk.diarization_result_id,
        audio_recording_id=spk.audio_recording_id,
        speaker_label=spk.speaker_label,
        display_name=spk.display_name,
        assigned_role=spk.assigned_role,  # type: ignore[arg-type]
        role_confirmed_by_user_id=spk.role_confirmed_by_user_id,
        role_confirmed_at=spk.role_confirmed_at,
        attribution_note=spk.attribution_note,
        total_speaking_seconds=spk.total_speaking_seconds,
        exclusive_speaking_seconds=spk.exclusive_speaking_seconds,
        turn_count=spk.turn_count,
        speaking_percentage=spk.speaking_percentage,
        is_additional_speaker=spk.is_additional_speaker,
        created_at=spk.created_at,
        updated_at=spk.updated_at,
    )


def _interval_to_schema(iv: SpeakerInterval) -> SpeakerIntervalResponse:
    return SpeakerIntervalResponse(
        id=iv.id,
        diarization_result_id=iv.diarization_result_id,
        detected_speaker_id=iv.detected_speaker_id,
        speaker_label=iv.speaker_label,
        timeline_kind=iv.timeline_kind,  # type: ignore[arg-type]
        sequence_index=iv.sequence_index,
        start_seconds=iv.start_seconds,
        end_seconds=iv.end_seconds,
        duration_seconds=iv.duration_seconds,
        is_overlapping=iv.is_overlapping,
        overlapping_speakers=list(iv.overlapping_speakers_json or []),
    )


def _attributed_segment_to_schema(
    seg: SpeakerAttributedSegment,
    *,
    speakers_by_label: dict[str, DetectedSpeaker],
) -> SpeakerAttributedSegmentResponse:
    spk = speakers_by_label.get(seg.speaker_label)
    return SpeakerAttributedSegmentResponse(
        id=seg.id,
        diarization_result_id=seg.diarization_result_id,
        transcription_result_id=seg.transcription_result_id,
        source_transcription_segment_id=seg.source_transcription_segment_id,
        detected_speaker_id=seg.detected_speaker_id,
        sequence_index=seg.sequence_index,
        speaker_label=seg.speaker_label,
        display_name=spk.display_name if spk else None,
        assigned_role=spk.assigned_role if spk else None,  # type: ignore[arg-type]
        attribution_status=seg.attribution_status,  # type: ignore[arg-type]
        attribution_confidence=seg.attribution_confidence,
        overlap_detected=seg.overlap_detected,
        split_from_word_timestamps=seg.split_from_word_timestamps,
        start_seconds=seg.start_seconds,
        end_seconds=seg.end_seconds,
        text=seg.text,
    )


def _result_to_schema(
    res: SpeakerDiarizationResult,
    *,
    latest_transcription_result_id: uuid.UUID | None,
    segments_override: list[SpeakerAttributedSegment] | None = None,
) -> SpeakerDiarizationResultResponse:
    speakers_by_label = {s.speaker_label: s for s in res.speakers}
    segs = (
        segments_override
        if segments_override is not None
        else list(res.attributed_segments)
    )
    is_stale = bool(
        latest_transcription_result_id is not None
        and res.transcription_result_id != latest_transcription_result_id
    )
    return SpeakerDiarizationResultResponse(
        id=res.id,
        company_id=res.company_id,
        audio_recording_id=res.audio_recording_id,
        diarization_job_id=res.diarization_job_id,
        transcription_result_id=res.transcription_result_id,
        is_stale_against_transcript=is_stale,
        model_name=res.model_name,
        model_attribution=res.model_attribution,
        processing_duration_seconds=res.processing_duration_seconds,
        audio_duration_seconds=res.audio_duration_seconds,
        detected_speaker_count=res.detected_speaker_count,
        expected_speaker_count=res.expected_speaker_count,
        possible_additional_speaker=res.possible_additional_speaker,
        overlap_segment_count=res.overlap_segment_count,
        total_overlap_seconds=res.total_overlap_seconds,
        total_speech_seconds=res.total_speech_seconds,
        summary_metadata_json=res.summary_metadata_json,
        created_at=res.created_at,
        updated_at=res.updated_at,
        speakers=[_speaker_to_schema(s) for s in res.speakers],
        intervals=[_interval_to_schema(iv) for iv in res.intervals],
        attributed_segments=[
            _attributed_segment_to_schema(s, speakers_by_label=speakers_by_label)
            for s in segs
        ],
    )


def _get_latest_transcript_for_recording(
    db: Session, *, recording_id: uuid.UUID, company_id: uuid.UUID
) -> TranscriptionResult | None:
    return db.scalar(
        select(TranscriptionResult)
        .options(selectinload(TranscriptionResult.segments))
        .where(
            TranscriptionResult.audio_recording_id == recording_id,
            TranscriptionResult.company_id == company_id,
        )
        .order_by(TranscriptionResult.created_at.desc())
        .limit(1)
    )


def _get_latest_diarization_result(
    db: Session, *, recording_id: uuid.UUID, company_id: uuid.UUID
) -> SpeakerDiarizationResult | None:
    return db.scalar(
        select(SpeakerDiarizationResult)
        .options(
            selectinload(SpeakerDiarizationResult.speakers),
            selectinload(SpeakerDiarizationResult.intervals),
            selectinload(SpeakerDiarizationResult.attributed_segments),
        )
        .where(
            SpeakerDiarizationResult.audio_recording_id == recording_id,
            SpeakerDiarizationResult.company_id == company_id,
        )
        .order_by(SpeakerDiarizationResult.created_at.desc())
        .limit(1)
    )


def start_diarization_job_for_admin(
    db: Session,
    *,
    admin_user: User,
    recording_id: uuid.UUID,
    payload: DiarizationStartRequest,
    settings: Settings,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> SpeakerDiarizationJobResponse:
    if not settings.diarization_enabled:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Local speaker diarization is disabled by environment configuration.",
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
            detail="Audio recording is deleted or unavailable for speaker analysis.",
        )

    active = db.scalar(
        select(SpeakerDiarizationJob).where(
            SpeakerDiarizationJob.audio_recording_id == rec.id,
            SpeakerDiarizationJob.status.in_(("QUEUED", "PROCESSING")),
        )
    )
    if active is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Speaker diarization job is already {active.status.lower()} for this recording.",
        )

    latest_transcript = _get_latest_transcript_for_recording(
        db, recording_id=rec.id, company_id=admin_user.company_id
    )

    try:
        job = SpeakerDiarizationJob(
            company_id=admin_user.company_id,
            audio_recording_id=rec.id,
            transcription_result_id=latest_transcript.id if latest_transcript else None,
            requested_by_user_id=admin_user.id,
            status="QUEUED",
            attempt_number=1,
            max_attempts=max(1, settings.diarization_max_retries),
            model_name=settings.diarization_model,
            device=settings.diarization_device,
            auto_speaker_count=payload.auto_speaker_count,
            expected_speakers=payload.expected_speakers,
            min_speakers=payload.min_speakers
            if payload.min_speakers is not None
            else settings.diarization_default_min_speakers,
            max_speakers=payload.max_speakers
            if payload.max_speakers is not None
            else settings.diarization_default_max_speakers,
            queued_at=utc_now(),
        )
        db.add(job)
        db.flush()

        record_audit_log(
            db,
            action="AI_DIARIZATION_QUEUED",
            resource_type="SPEAKER_DIARIZATION_JOB",
            company_id=admin_user.company_id,
            actor_user_id=admin_user.id,
            actor_role="ADMIN",
            resource_id=str(job.id),
            ip_address=ip_address,
            user_agent=user_agent,
            details={
                "recording_id": str(rec.id),
                "auto_speaker_count": job.auto_speaker_count,
                "expected_speakers": job.expected_speakers,
            },
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An active speaker diarization job is already running for this recording.",
        ) from exc

    db.refresh(job)
    return _job_to_schema(job)


def retry_diarization_job_for_admin(
    db: Session,
    *,
    admin_user: User,
    job_id: uuid.UUID,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> SpeakerDiarizationJobResponse:
    job = db.scalar(
        select(SpeakerDiarizationJob).where(
            SpeakerDiarizationJob.id == job_id,
            SpeakerDiarizationJob.company_id == admin_user.company_id,
        )
    )
    if job is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Speaker diarization job not found.",
        )
    if job.status in ("QUEUED", "PROCESSING"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Job is currently {job.status.lower()} and cannot be retried.",
        )
    if job.status == "COMPLETED":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Completed diarization job already succeeded; start a new analysis on the recording instead.",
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
            detail="Associated audio file is deleted or unavailable.",
        )

    other_active = db.scalar(
        select(SpeakerDiarizationJob).where(
            SpeakerDiarizationJob.audio_recording_id == rec.id,
            SpeakerDiarizationJob.status.in_(("QUEUED", "PROCESSING")),
        )
    )
    if other_active is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Another diarization job is already active for this recording.",
        )

    latest_transcript = _get_latest_transcript_for_recording(
        db, recording_id=rec.id, company_id=admin_user.company_id
    )
    job.transcription_result_id = latest_transcript.id if latest_transcript else None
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
        action="AI_DIARIZATION_RETRIED",
        resource_type="SPEAKER_DIARIZATION_JOB",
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


def get_diarization_job_status_for_admin(
    db: Session, *, admin_user: User, job_id: uuid.UUID
) -> SpeakerDiarizationJobResponse:
    job = db.scalar(
        select(SpeakerDiarizationJob).where(
            SpeakerDiarizationJob.id == job_id,
            SpeakerDiarizationJob.company_id == admin_user.company_id,
        )
    )
    if job is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Speaker diarization job not found.",
        )
    return _job_to_schema(job)


def get_recording_diarization_workspace_for_admin(
    db: Session,
    *,
    admin_user: User,
    recording_id: uuid.UUID,
    settings: Settings,
) -> RecordingDiarizationWorkspaceResponse:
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
        select(SpeakerDiarizationJob)
        .where(
            SpeakerDiarizationJob.audio_recording_id == recording_id,
            SpeakerDiarizationJob.company_id == admin_user.company_id,
        )
        .order_by(SpeakerDiarizationJob.created_at.desc())
        .limit(1)
    )
    latest_result = _get_latest_diarization_result(
        db, recording_id=recording_id, company_id=admin_user.company_id
    )
    latest_tx_id = db.scalar(
        select(TranscriptionResult.id)
        .where(
            TranscriptionResult.audio_recording_id == recording_id,
            TranscriptionResult.company_id == admin_user.company_id,
        )
        .order_by(TranscriptionResult.created_at.desc())
        .limit(1)
    )

    computed_status = latest_job.status if latest_job else "NOT_STARTED"
    return RecordingDiarizationWorkspaceResponse(
        audio_recording_id=recording_id,
        diarization_enabled=settings.diarization_enabled,
        status=computed_status,  # type: ignore[arg-type]
        latest_job=_job_to_schema(latest_job) if latest_job else None,
        latest_result=_result_to_schema(
            latest_result, latest_transcription_result_id=latest_tx_id
        )
        if latest_result
        else None,
    )


def list_detected_speakers_for_admin(
    db: Session, *, admin_user: User, recording_id: uuid.UUID
) -> list[DetectedSpeakerResponse]:
    res = _get_latest_diarization_result(
        db, recording_id=recording_id, company_id=admin_user.company_id
    )
    if res is None:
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
        return []
    return [_speaker_to_schema(s) for s in res.speakers]


def list_speaker_intervals_for_admin(
    db: Session,
    *,
    admin_user: User,
    recording_id: uuid.UUID,
    timeline_kind: str | None = None,
) -> list[SpeakerIntervalResponse]:
    res = _get_latest_diarization_result(
        db, recording_id=recording_id, company_id=admin_user.company_id
    )
    if res is None:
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
        return []
    intervals = list(res.intervals)
    if timeline_kind in ("REGULAR", "EXCLUSIVE"):
        intervals = [iv for iv in intervals if iv.timeline_kind == timeline_kind]
    return [_interval_to_schema(iv) for iv in intervals]


def get_speaker_attributed_transcript_for_admin(
    db: Session,
    *,
    admin_user: User,
    recording_id: uuid.UUID,
    speaker_label: str | None = None,
    search: str | None = None,
) -> SpeakerDiarizationResultResponse:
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

    res = _get_latest_diarization_result(
        db, recording_id=recording_id, company_id=admin_user.company_id
    )
    if res is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Speaker diarization results are not available yet for this recording.",
        )

    latest_tx_id = db.scalar(
        select(TranscriptionResult.id)
        .where(
            TranscriptionResult.audio_recording_id == recording_id,
            TranscriptionResult.company_id == admin_user.company_id,
        )
        .order_by(TranscriptionResult.created_at.desc())
        .limit(1)
    )
    segs = list(res.attributed_segments)
    if speaker_label and speaker_label.strip():
        target = speaker_label.strip()
        segs = [s for s in segs if s.speaker_label == target]
    if search and search.strip():
        q = search.strip().lower()
        segs = [s for s in segs if q in s.text.lower()]

    return _result_to_schema(
        res, latest_transcription_result_id=latest_tx_id, segments_override=segs
    )


def update_speaker_attribution_for_admin(
    db: Session,
    *,
    admin_user: User,
    recording_id: uuid.UUID,
    speaker_id: uuid.UUID,
    payload: SpeakerAttributionUpdateRequest,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> DetectedSpeakerResponse:
    res = _get_latest_diarization_result(
        db, recording_id=recording_id, company_id=admin_user.company_id
    )
    if res is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Speaker diarization result not found for recording.",
        )

    spk = db.scalar(
        select(DetectedSpeaker).where(
            DetectedSpeaker.id == speaker_id,
            DetectedSpeaker.diarization_result_id == res.id,
            DetectedSpeaker.company_id == admin_user.company_id,
        )
    )
    if spk is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Detected speaker not found.",
        )

    clean_display = " ".join((payload.display_name or "").split()).strip()
    spk.display_name = clean_display[:120] or None
    spk.assigned_role = payload.assigned_role
    spk.attribution_note = (payload.attribution_note or "").strip()[:255] or None
    spk.role_confirmed_by_user_id = admin_user.id
    spk.role_confirmed_at = utc_now()

    from app.modules.transcription.analysis_service import mark_analyses_stale_for_recording
    from app.modules.transcription.price_verification_service import (
        mark_price_verifications_stale_for_recording,
    )

    mark_analyses_stale_for_recording(
        db,
        recording_id=recording_id,
        company_id=admin_user.company_id,
        reason="Speaker role or display label updated; re-analyze to reflect updated speaker context.",
    )
    mark_price_verifications_stale_for_recording(
        db,
        recording_id=recording_id,
        company_id=admin_user.company_id,
        reason="Verified speaker role updated; re-run price verification to update speaker attribution.",
    )

    record_audit_log(
        db,
        action="AI_SPEAKER_ROLE_UPDATED",
        resource_type="DETECTED_SPEAKER",
        company_id=admin_user.company_id,
        actor_user_id=admin_user.id,
        actor_role="ADMIN",
        resource_id=str(spk.id),
        ip_address=ip_address,
        user_agent=user_agent,
        details={
            "recording_id": str(recording_id),
            "speaker_label": spk.speaker_label,
            "assigned_role": spk.assigned_role,
            "has_display_name": bool(spk.display_name),
        },
    )
    db.commit()
    db.refresh(spk)
    return _speaker_to_schema(spk)


def realign_existing_diarization_for_admin(
    db: Session,
    *,
    admin_user: User,
    recording_id: uuid.UUID,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> SpeakerDiarizationResultResponse:
    """Re-align stored diarization intervals against the latest TranscriptionResult without re-running Pyannote."""
    res = _get_latest_diarization_result(
        db, recording_id=recording_id, company_id=admin_user.company_id
    )
    if res is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No completed diarization result exists for this recording.",
        )

    latest_tx = _get_latest_transcript_for_recording(
        db, recording_id=recording_id, company_id=admin_user.company_id
    )
    if latest_tx is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="No completed transcript exists yet to align speakers against.",
        )

    raw_intervals = [
        RawDiarizationInterval(
            speaker_label=iv.speaker_label,
            timeline_kind=iv.timeline_kind,
            start_seconds=iv.start_seconds,
            end_seconds=iv.end_seconds,
        )
        for iv in res.intervals
    ]
    reg = [iv for iv in raw_intervals if iv.timeline_kind == "REGULAR"]
    exc = [iv for iv in raw_intervals if iv.timeline_kind == "EXCLUSIVE"]
    tx_inputs = [
        SourceTranscriptSegmentInput(
            source_segment_id=s.id,
            sequence_index=s.sequence_index,
            start_seconds=s.start_seconds,
            end_seconds=s.end_seconds,
            text=s.text,
            words_json=s.words_json,
        )
        for s in latest_tx.segments
    ]
    aligned = align_transcript_to_speakers(
        transcription_segments=tx_inputs,
        regular_intervals=reg,
        exclusive_intervals=exc,
    )

    speakers_by_label = {s.speaker_label: s for s in res.speakers}
    for old_seg in list(res.attributed_segments):
        db.delete(old_seg)
    db.flush()

    for seg in aligned:
        spk = speakers_by_label.get(seg.speaker_label)
        db.add(
            SpeakerAttributedSegment(
                company_id=res.company_id,
                diarization_result_id=res.id,
                transcription_result_id=latest_tx.id,
                source_transcription_segment_id=seg.source_transcription_segment_id,
                detected_speaker_id=spk.id if spk else None,
                sequence_index=seg.sequence_index,
                speaker_label=seg.speaker_label,
                attribution_status=seg.attribution_status,
                attribution_confidence=seg.attribution_confidence,
                overlap_detected=seg.overlap_detected,
                split_from_word_timestamps=seg.split_from_word_timestamps,
                start_seconds=seg.start_seconds,
                end_seconds=seg.end_seconds,
                text=seg.text,
            )
        )

    res.transcription_result_id = latest_tx.id
    from app.modules.transcription.analysis_service import mark_analyses_stale_for_recording
    from app.modules.transcription.price_verification_service import (
        mark_price_verifications_stale_for_recording,
    )

    mark_analyses_stale_for_recording(
        db,
        recording_id=recording_id,
        company_id=admin_user.company_id,
        reason="Speaker diarization re-aligned against transcript; re-analyze conversation.",
    )
    mark_price_verifications_stale_for_recording(
        db,
        recording_id=recording_id,
        company_id=admin_user.company_id,
        reason="Speaker diarization re-aligned against transcript; re-run price verification.",
    )
    record_audit_log(
        db,
        action="AI_DIARIZATION_REALIGNED",
        resource_type="SPEAKER_DIARIZATION_RESULT",
        company_id=admin_user.company_id,
        actor_user_id=admin_user.id,
        actor_role="ADMIN",
        resource_id=str(res.id),
        ip_address=ip_address,
        user_agent=user_agent,
        details={"transcription_result_id": str(latest_tx.id), "segments": len(aligned)},
    )
    db.commit()

    refreshed = _get_latest_diarization_result(
        db, recording_id=recording_id, company_id=admin_user.company_id
    )
    assert refreshed is not None
    return _result_to_schema(refreshed, latest_transcription_result_id=latest_tx.id)


def _format_ts(seconds: float, *, srt: bool) -> str:
    ms_total = max(0, int(round(seconds * 1000)))
    hours, rem = divmod(ms_total, 3600000)
    minutes, rem = divmod(rem, 60000)
    secs, ms = divmod(rem, 1000)
    sep = "," if srt else "."
    return f"{hours:02d}:{minutes:02d}:{secs:02d}{sep}{ms:03d}"


def _format_speaker_prefix(seg: SpeakerAttributedSegmentResponse) -> str:
    if seg.attribution_status == "UNCERTAIN" or seg.speaker_label == "UNCERTAIN":
        base = "Uncertain Speaker"
    elif seg.display_name:
        base = f"{seg.display_name} ({seg.speaker_label})"
    else:
        base = seg.speaker_label
    if seg.assigned_role and seg.assigned_role != "UNKNOWN":
        role_map = {
            "SALESPERSON": "Salesperson",
            "CUSTOMER": "Customer",
            "ADDITIONAL_PARTICIPANT": "Additional Participant",
        }
        base = f"{base} [{role_map.get(seg.assigned_role, seg.assigned_role)}]"
    if seg.overlap_detected:
        base = f"{base} [Overlap]"
    return base


def export_speaker_transcript_for_admin(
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

    res = get_speaker_attributed_transcript_for_admin(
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
            f"BuildGuard AI — Speaker-Wise Transcript: {rec.title}",
            f"Diarization Model: {res.model_attribution}",
            f"Detected Speakers: {res.detected_speaker_count} | Overlap Duration: {res.total_overlap_seconds:.1f}s",
            "Notice: Automated AI speaker attribution and transcript. Confirm speaker roles & spoken figures against audio.",
            "",
        ]
        for seg in res.attributed_segments:
            prefix = _format_speaker_prefix(seg)
            lines.append(
                f"[{_format_ts(seg.start_seconds, srt=False)} -> {_format_ts(seg.end_seconds, srt=False)}] {prefix}: {seg.text}"
            )
        if not res.attributed_segments:
            lines.append("(No attributed speech segments available yet)")
        payload = "\n".join(lines) + "\n"
        media_type = "text/plain; charset=utf-8"
        filename = f"{base_slug}_speaker_transcript.txt"
    elif fmt == "srt":
        blocks = []
        for idx, seg in enumerate(res.attributed_segments, start=1):
            prefix = _format_speaker_prefix(seg)
            blocks.append(
                f"{idx}\n{_format_ts(seg.start_seconds, srt=True)} --> {_format_ts(seg.end_seconds, srt=True)}\n{prefix}: {seg.text}\n"
            )
        payload = "\n".join(blocks)
        media_type = "application/x-subrip; charset=utf-8"
        filename = f"{base_slug}_speaker_subtitles.srt"
    elif fmt == "vtt":
        blocks = ["WEBVTT", ""]
        for seg in res.attributed_segments:
            prefix = _format_speaker_prefix(seg)
            blocks.append(
                f"{_format_ts(seg.start_seconds, srt=False)} --> {_format_ts(seg.end_seconds, srt=False)}\n{prefix}: {seg.text}\n"
            )
        payload = "\n".join(blocks)
        media_type = "text/vtt; charset=utf-8"
        filename = f"{base_slug}_speaker_subtitles.vtt"
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported export format. Allowed formats: txt, srt, vtt.",
        )

    record_audit_log(
        db,
        action="AI_SPEAKER_TRANSCRIPT_EXPORTED",
        resource_type="SPEAKER_DIARIZATION_RESULT",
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
# Durable PostgreSQL Diarization Worker Functions
# ---------------------------------------------------------------------------


def recover_stale_diarization_jobs(db: Session, *, settings: Settings) -> int:
    """Re-queue or fail stale PROCESSING diarization jobs whose heartbeat expired."""
    cutoff = utc_now() - timedelta(
        seconds=max(30, settings.diarization_stale_job_timeout_seconds)
    )
    stale_jobs = db.scalars(
        select(SpeakerDiarizationJob).where(
            SpeakerDiarizationJob.status == "PROCESSING",
            or_(
                and_(
                    SpeakerDiarizationJob.heartbeat_at.is_not(None),
                    SpeakerDiarizationJob.heartbeat_at < cutoff,
                ),
                and_(
                    SpeakerDiarizationJob.heartbeat_at.is_(None),
                    SpeakerDiarizationJob.started_at < cutoff,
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
                "Recovered stale diarization worker lock; automatically re-queued."
            )
        else:
            job.status = "FAILED"
            job.completed_at = utc_now()
            job.error_message = (
                "Diarization worker timed out or stopped after maximum retries."
            )
        recovered += 1

    if recovered:
        db.commit()
    return recovered


def claim_next_queued_diarization_job(
    db: Session, *, worker_id: str
) -> SpeakerDiarizationJob | None:
    """Atomically claim oldest QUEUED diarization job with FOR UPDATE SKIP LOCKED."""
    job = db.scalar(
        select(SpeakerDiarizationJob)
        .where(SpeakerDiarizationJob.status == "QUEUED")
        .order_by(SpeakerDiarizationJob.queued_at.asc())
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


def update_diarization_job_heartbeat(db: Session, *, job_id: uuid.UUID) -> None:
    job = db.scalar(
        select(SpeakerDiarizationJob).where(
            SpeakerDiarizationJob.id == job_id,
            SpeakerDiarizationJob.status == "PROCESSING",
        )
    )
    if job is not None:
        job.heartbeat_at = utc_now()
        db.commit()


def process_claimed_diarization_job(
    db: Session,
    *,
    job_id: uuid.UUID,
    settings: Settings,
    engine: DiarizationEngineProtocol | None = None,
) -> SpeakerDiarizationJob:
    """Decode audio in-memory, run Pyannote Community-1, reconcile transcript & persist."""
    job = db.scalar(
        select(SpeakerDiarizationJob).where(SpeakerDiarizationJob.id == job_id)
    )
    if job is None:
        raise ValueError(f"Diarization job {job_id} does not exist.")

    started_wall = time.perf_counter()
    active_engine = engine or get_default_diarization_engine()

    try:
        rec = db.scalar(
            select(AudioRecording).where(AudioRecording.id == job.audio_recording_id)
        )
        if rec is None or rec.status != "AVAILABLE" or not rec.object_key:
            raise ValueError("Source audio recording is missing or deleted.")

        storage = get_storage_backend(settings)
        source_bytes = storage.read_bytes(rec.object_key)
        ext = rec.object_key.rsplit(".", 1)[-1] if "." in rec.object_key else "bin"

        waveform, decoded_duration = decode_audio_to_mono_16k_float32(
            source_bytes=source_bytes, source_extension=ext
        )
        output = active_engine.diarize_waveform(
            waveform=waveform,
            sample_rate=16000,
            audio_duration_seconds=decoded_duration,
            auto_speaker_count=job.auto_speaker_count,
            expected_speakers=job.expected_speakers,
            min_speakers=job.min_speakers,
            max_speakers=job.max_speakers,
            settings=settings,
        )

        # Ensure exclusive fallback exists if a custom/test engine only emits REGULAR intervals
        reg_intervals = [
            iv for iv in output.intervals if iv.timeline_kind == "REGULAR"
        ]
        exc_intervals = [
            iv for iv in output.intervals if iv.timeline_kind == "EXCLUSIVE"
        ]
        if not exc_intervals and reg_intervals:
            exc_intervals = [
                RawDiarizationInterval(
                    speaker_label=iv.speaker_label,
                    timeline_kind="EXCLUSIVE",
                    start_seconds=iv.start_seconds,
                    end_seconds=iv.end_seconds,
                )
                for iv in reg_intervals
            ]

        all_raw = reg_intervals + exc_intervals
        overlap_windows = compute_overlapping_windows(reg_intervals)
        enriched_intervals = enrich_intervals_with_overlaps(all_raw, overlap_windows)
        speaker_stats, possible_additional = compute_speaker_statistics(
            regular_intervals=reg_intervals,
            exclusive_intervals=exc_intervals,
            expected_speaker_count=job.expected_speakers,
        )

        # Resolve latest transcript for reconciliation without altering original transcript rows
        target_tx = _get_latest_transcript_for_recording(
            db, recording_id=rec.id, company_id=rec.company_id
        )
        aligned_segments = []
        if target_tx is not None:
            tx_inputs = [
                SourceTranscriptSegmentInput(
                    source_segment_id=s.id,
                    sequence_index=s.sequence_index,
                    start_seconds=s.start_seconds,
                    end_seconds=s.end_seconds,
                    text=s.text,
                    words_json=s.words_json,
                )
                for s in target_tx.segments
            ]
            aligned_segments = align_transcript_to_speakers(
                transcription_segments=tx_inputs,
                regular_intervals=reg_intervals,
                exclusive_intervals=exc_intervals,
                overlap_windows=overlap_windows,
            )

        # Carry forward previously confirmed roles on the same speaker_label if reprocessing
        prev_res = _get_latest_diarization_result(
            db, recording_id=rec.id, company_id=rec.company_id
        )
        prev_roles = (
            {s.speaker_label: s for s in prev_res.speakers} if prev_res else {}
        )

        existing_for_job = db.scalar(
            select(SpeakerDiarizationResult).where(
                SpeakerDiarizationResult.diarization_job_id == job.id
            )
        )
        if existing_for_job is not None:
            db.delete(existing_for_job)
            db.flush()

        elapsed = round(time.perf_counter() - started_wall, 3)
        total_overlap_sec = round(sum(w.duration_seconds for w in overlap_windows), 3)
        total_speech_sec = round(
            sum(s.total_speaking_seconds for s in speaker_stats), 3
        )

        res = SpeakerDiarizationResult(
            company_id=job.company_id,
            audio_recording_id=rec.id,
            diarization_job_id=job.id,
            transcription_result_id=target_tx.id if target_tx else None,
            model_name=output.model_name,
            model_attribution=output.attribution_note,
            processing_duration_seconds=output.processing_duration_seconds or elapsed,
            audio_duration_seconds=decoded_duration or rec.duration_seconds,
            detected_speaker_count=len(speaker_stats),
            expected_speaker_count=job.expected_speakers,
            possible_additional_speaker=possible_additional,
            overlap_segment_count=len(overlap_windows),
            total_overlap_seconds=total_overlap_sec,
            total_speech_seconds=total_speech_sec,
            summary_metadata_json={
                "auto_speaker_count": job.auto_speaker_count,
                "min_speakers": job.min_speakers,
                "max_speakers": job.max_speakers,
                "regular_interval_count": len(reg_intervals),
                "exclusive_interval_count": len(exc_intervals),
            },
        )
        db.add(res)
        db.flush()

        speakers_by_label: dict[str, DetectedSpeaker] = {}
        for st in speaker_stats:
            prev = prev_roles.get(st.speaker_label)
            dsp = DetectedSpeaker(
                company_id=job.company_id,
                diarization_result_id=res.id,
                audio_recording_id=rec.id,
                speaker_label=st.speaker_label,
                display_name=prev.display_name if prev else None,
                assigned_role=prev.assigned_role if prev else "UNKNOWN",
                role_confirmed_by_user_id=prev.role_confirmed_by_user_id if prev else None,
                role_confirmed_at=prev.role_confirmed_at if prev else None,
                attribution_note=prev.attribution_note if prev else None,
                total_speaking_seconds=st.total_speaking_seconds,
                exclusive_speaking_seconds=st.exclusive_speaking_seconds,
                turn_count=st.turn_count,
                speaking_percentage=st.speaking_percentage,
                is_additional_speaker=st.is_additional_speaker,
            )
            db.add(dsp)
            speakers_by_label[st.speaker_label] = dsp
        db.flush()

        for iv in enriched_intervals:
            dsp = speakers_by_label.get(iv.speaker_label)
            db.add(
                SpeakerInterval(
                    company_id=job.company_id,
                    diarization_result_id=res.id,
                    detected_speaker_id=dsp.id if dsp else None,
                    speaker_label=iv.speaker_label,
                    timeline_kind=iv.timeline_kind,
                    sequence_index=iv.sequence_index,
                    start_seconds=iv.start_seconds,
                    end_seconds=iv.end_seconds,
                    duration_seconds=iv.duration_seconds,
                    is_overlapping=iv.is_overlapping,
                    overlapping_speakers_json=iv.overlapping_speakers or None,
                )
            )

        for seg in aligned_segments:
            dsp = speakers_by_label.get(seg.speaker_label)
            db.add(
                SpeakerAttributedSegment(
                    company_id=job.company_id,
                    diarization_result_id=res.id,
                    transcription_result_id=target_tx.id if target_tx else None,
                    source_transcription_segment_id=seg.source_transcription_segment_id,
                    detected_speaker_id=dsp.id if dsp else None,
                    sequence_index=seg.sequence_index,
                    speaker_label=seg.speaker_label,
                    attribution_status=seg.attribution_status,
                    attribution_confidence=seg.attribution_confidence,
                    overlap_detected=seg.overlap_detected,
                    split_from_word_timestamps=seg.split_from_word_timestamps,
                    start_seconds=seg.start_seconds,
                    end_seconds=seg.end_seconds,
                    text=seg.text,
                )
            )

        job.transcription_result_id = target_tx.id if target_tx else None
        job.status = "COMPLETED"
        job.completed_at = utc_now()
        job.heartbeat_at = job.completed_at
        job.processing_duration_seconds = elapsed
        job.error_message = None

        from app.modules.transcription.analysis_service import mark_analyses_stale_for_recording
        from app.modules.transcription.price_verification_service import (
            mark_price_verifications_stale_for_recording,
        )

        mark_analyses_stale_for_recording(
            db,
            recording_id=rec.id,
            company_id=job.company_id,
            reason="New Pyannote speaker diarization completed; re-analyze conversation to include updated speakers.",
        )
        mark_price_verifications_stale_for_recording(
            db,
            recording_id=rec.id,
            company_id=job.company_id,
            reason="New Pyannote speaker diarization completed; re-run price verification.",
        )
        from app.modules.transcription.pipeline_service import (
            mark_pipelines_and_reports_stale_for_recording,
            on_stage_job_transition,
        )

        mark_pipelines_and_reports_stale_for_recording(
            db,
            recording_id=rec.id,
            company_id=job.company_id,
            reason="New Pyannote speaker diarization completed; re-run AI pipeline or regenerate report.",
        )

        record_audit_log(
            db,
            action="AI_DIARIZATION_COMPLETED",
            resource_type="SPEAKER_DIARIZATION_JOB",
            company_id=job.company_id,
            actor_user_id=job.requested_by_user_id,
            actor_role="SYSTEM",
            resource_id=str(job.id),
            details={
                "recording_id": str(rec.id),
                "detected_speaker_count": res.detected_speaker_count,
                "possible_additional_speaker": res.possible_additional_speaker,
                "overlap_segment_count": res.overlap_segment_count,
                "processing_duration_seconds": elapsed,
            },
        )
        db.commit()
        on_stage_job_transition(
            db,
            recording_id=rec.id,
            stage_name="SPEAKER_DIARIZATION",
            job_id=job.id,
            job_status="COMPLETED",
            settings=settings,
        )
    except Exception as exc:
        db.rollback()
        err_msg = _sanitize_error_message(exc)
        logger.exception("Diarization job %s failed cleanly: %s", job_id, err_msg)
        failed = db.scalar(
            select(SpeakerDiarizationJob).where(SpeakerDiarizationJob.id == job_id)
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
                action="AI_DIARIZATION_FAILED",
                resource_type="SPEAKER_DIARIZATION_JOB",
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
                stage_name="SPEAKER_DIARIZATION",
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


def run_diarization_worker_iteration(
    db: Session,
    *,
    worker_id: str,
    settings: Settings,
    engine: DiarizationEngineProtocol | None = None,
) -> SpeakerDiarizationJob | None:
    """Recover stale locks then claim and process at most one queued diarization job."""
    recover_stale_diarization_jobs(db, settings=settings)
    job = claim_next_queued_diarization_job(db, worker_id=worker_id)
    if job is None:
        return None
    return process_claimed_diarization_job(
        db, job_id=job.id, settings=settings, engine=engine
    )
