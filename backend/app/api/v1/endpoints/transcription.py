"""Administrator-only Phase 6.1 AI Audio Transcription endpoints."""

from __future__ import annotations

import uuid
from datetime import datetime
from pathlib import Path

from fastapi import (
    APIRouter,
    Body,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    Response,
    UploadFile,
    status,
)
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.storage import build_audio_range_response
from app.db.session import get_db
from app.modules.identity.dependencies import get_client_ip, get_user_agent, require_admin
from app.modules.identity.models import User
from app.modules.transcription import (
    analysis_service,
    diarization_service,
    price_verification_service,
    service,
)
from app.modules.transcription.analysis_schemas import (
    ConversationAnalysisFindingResponse,
    ConversationAnalysisJobResponse,
    FindingReviewUpdateRequest,
    OllamaHealthResponse,
    RecordingAnalysisWorkspaceResponse,
    TranscriptCorrectionCreateRequest,
    TranscriptCorrectionResponse,
)
from app.modules.transcription.price_verification_schemas import (
    MonetaryStatementCorrectionRequest,
    PriceFindingReviewUpdateRequest,
    PriceVerificationFindingResponse,
    PriceVerificationResultResponse,
    PriceVerificationStartRequest,
    PropertyMatchConfirmRequest,
    PropertyPriceVerificationJobResponse,
    RecordingPriceVerificationWorkspaceResponse,
)
from app.modules.transcription.audio_pipeline import build_normalized_wav_playback_bytes
from app.modules.transcription.diarization_schemas import (
    DetectedSpeakerResponse,
    DiarizationStartRequest,
    RecordingDiarizationWorkspaceResponse,
    SpeakerAttributionUpdateRequest,
    SpeakerDiarizationJobResponse,
    SpeakerDiarizationResultResponse,
    SpeakerIntervalResponse,
)
from app.modules.transcription.schemas import (
    AudioRecordingDeleteRequest,
    AudioRecordingDetailResponse,
    AudioRecordingResponse,
    PaginatedAudioRecordingsResponse,
    TranscriptionJobResponse,
    TranscriptionOverviewResponse,
    TranscriptionResultResponse,
    TranscriptionSegmentResponse,
    TranscriptionStartRequest,
)

router = APIRouter(prefix="/ai/transcription", tags=["ai-transcription"])


@router.get("/overview", response_model=TranscriptionOverviewResponse)
def get_transcription_overview(
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> TranscriptionOverviewResponse:
    return service.get_transcription_overview_for_admin(
        db, admin_user=admin_user, settings=settings
    )


@router.post(
    "/recordings",
    response_model=AudioRecordingDetailResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_audio_recording(
    request: Request,
    file: UploadFile = File(...),
    title: str = Form(...),
    consent_confirmed: bool = Form(...),
    customer_id: uuid.UUID | None = Form(default=None),
    employee_id: uuid.UUID | None = Form(default=None),
    business_call_id: uuid.UUID | None = Form(default=None),
    recorded_at: datetime | None = Form(default=None),
    notes: str | None = Form(default=None),
    start_transcription: bool = Form(default=True),
    requested_language: str = Form(default="auto"),
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AudioRecordingDetailResponse:
    max_bytes = max(1, settings.max_audio_upload_mb) * 1024 * 1024
    chunks: list[bytes] = []
    total_read = 0
    while True:
        chunk = await file.read(1024 * 1024)
        if not chunk:
            break
        total_read += len(chunk)
        if total_read > max_bytes:
            await file.close()
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail=f"Audio upload exceeds maximum allowed limit of {settings.max_audio_upload_mb} MB.",
            )
        chunks.append(chunk)
    await file.close()

    return service.upload_manual_audio_recording(
        db,
        admin_user=admin_user,
        settings=settings,
        file_bytes=b"".join(chunks),
        original_filename=file.filename,
        declared_mime=file.content_type,
        title=title,
        consent_confirmed=consent_confirmed,
        customer_id=customer_id,
        employee_id=employee_id,
        business_call_id=business_call_id,
        recorded_at=recorded_at,
        notes=notes,
        start_transcription=start_transcription,
        requested_language=requested_language,
        ip_address=get_client_ip(request),
        user_agent=get_user_agent(request),
    )


@router.get("/recordings", response_model=PaginatedAudioRecordingsResponse)
def list_audio_recordings(
    search: str | None = Query(default=None, max_length=120),
    job_status: str | None = Query(default=None),
    language: str | None = Query(default=None, max_length=16),
    source_type: str | None = Query(default=None),
    include_deleted: bool = Query(default=False),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> PaginatedAudioRecordingsResponse:
    return service.list_audio_recordings_for_admin(
        db,
        admin_user=admin_user,
        search=search,
        job_status=job_status,
        language=language,
        source_type=source_type,
        include_deleted=include_deleted,
        page=page,
        page_size=page_size,
    )


@router.get("/recordings/{recording_id}", response_model=AudioRecordingDetailResponse)
def get_audio_recording_detail(
    recording_id: uuid.UUID,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> AudioRecordingDetailResponse:
    return service.get_recording_detail_for_admin(
        db, admin_user=admin_user, recording_id=recording_id
    )


@router.get("/recordings/{recording_id}/stream")
def stream_audio_recording(
    recording_id: uuid.UUID,
    request: Request,
    normalized: bool = Query(default=False),
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Response:
    rec, content = service.load_recording_bytes_for_admin(
        db,
        admin_user=admin_user,
        recording_id=recording_id,
        settings=settings,
        ip_address=get_client_ip(request),
        user_agent=get_user_agent(request),
    )
    if normalized:
        ext = Path(rec.object_key or rec.original_filename or "audio.bin").suffix or ".bin"
        wav_bytes = build_normalized_wav_playback_bytes(
            source_bytes=content,
            source_extension=ext.lstrip("."),
        )
        return build_audio_range_response(
            content=wav_bytes,
            media_type="audio/wav",
            filename=f"{Path(rec.original_filename or 'recording').stem}_normalized.wav",
            request=request,
        )
    return build_audio_range_response(
        content=content,
        media_type=rec.mime_type or "audio/mpeg",
        filename=rec.original_filename or f"recording_{recording_id}",
        request=request,
    )


@router.delete("/recordings/{recording_id}", response_model=AudioRecordingResponse)
def delete_audio_recording(
    recording_id: uuid.UUID,
    request: Request,
    payload: AudioRecordingDeleteRequest | None = Body(default=None),
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AudioRecordingResponse:
    reason = payload.reason if payload else "Administrator manual deletion"
    return service.delete_manual_recording_for_admin(
        db,
        admin_user=admin_user,
        recording_id=recording_id,
        reason=reason,
        settings=settings,
        ip_address=get_client_ip(request),
        user_agent=get_user_agent(request),
    )


@router.post(
    "/recordings/{recording_id}/jobs",
    response_model=TranscriptionJobResponse,
    status_code=status.HTTP_201_CREATED,
)
def start_transcription_job(
    recording_id: uuid.UUID,
    request: Request,
    payload: TranscriptionStartRequest | None = None,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> TranscriptionJobResponse:
    req_lang = payload.requested_language if payload else settings.whisper_language
    return service.start_transcription_job_for_admin(
        db,
        admin_user=admin_user,
        recording_id=recording_id,
        requested_language=req_lang,
        settings=settings,
        ip_address=get_client_ip(request),
        user_agent=get_user_agent(request),
    )


@router.get("/jobs/{job_id}", response_model=TranscriptionJobResponse)
def get_transcription_job_status(
    job_id: uuid.UUID,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> TranscriptionJobResponse:
    return service.get_job_status_for_admin(db, admin_user=admin_user, job_id=job_id)


@router.post("/jobs/{job_id}/retry", response_model=TranscriptionJobResponse)
def retry_transcription_job(
    job_id: uuid.UUID,
    request: Request,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> TranscriptionJobResponse:
    return service.retry_transcription_job_for_admin(
        db,
        admin_user=admin_user,
        job_id=job_id,
        settings=settings,
        ip_address=get_client_ip(request),
        user_agent=get_user_agent(request),
    )


@router.get(
    "/recordings/{recording_id}/transcript",
    response_model=TranscriptionResultResponse,
)
def get_recording_transcript(
    recording_id: uuid.UUID,
    search: str | None = Query(default=None, max_length=120),
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> TranscriptionResultResponse:
    return service.get_transcript_for_admin(
        db,
        admin_user=admin_user,
        recording_id=recording_id,
        search=search,
    )


@router.get(
    "/recordings/{recording_id}/segments",
    response_model=list[TranscriptionSegmentResponse],
)
def get_recording_segments(
    recording_id: uuid.UUID,
    search: str | None = Query(default=None, max_length=120),
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> list[TranscriptionSegmentResponse]:
    res = service.get_transcript_for_admin(
        db,
        admin_user=admin_user,
        recording_id=recording_id,
        search=search,
    )
    return res.segments


@router.get("/recordings/{recording_id}/export")
def export_recording_transcript(
    recording_id: uuid.UUID,
    request: Request,
    format: str = Query(default="txt", pattern="^(txt|srt|vtt)$"),
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Response:
    payload, media_type, filename = service.export_transcript_for_admin(
        db,
        admin_user=admin_user,
        recording_id=recording_id,
        export_format=format,
        ip_address=get_client_ip(request),
        user_agent=get_user_agent(request),
    )
    return Response(
        content=payload.encode("utf-8"),
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


# ---------------------------------------------------------------------------
# Phase 6.2: Local Speaker Diarization & Speaker-Attributed Transcript Routes
# ---------------------------------------------------------------------------


@router.post(
    "/recordings/{recording_id}/diarization/jobs",
    response_model=SpeakerDiarizationJobResponse,
    status_code=status.HTTP_201_CREATED,
)
def start_recording_diarization(
    recording_id: uuid.UUID,
    request: Request,
    payload: DiarizationStartRequest | None = Body(default=None),
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> SpeakerDiarizationJobResponse:
    req = payload or DiarizationStartRequest()
    return diarization_service.start_diarization_job_for_admin(
        db,
        admin_user=admin_user,
        recording_id=recording_id,
        payload=req,
        settings=settings,
        ip_address=get_client_ip(request),
        user_agent=get_user_agent(request),
    )


@router.get(
    "/recordings/{recording_id}/diarization",
    response_model=RecordingDiarizationWorkspaceResponse,
)
def get_recording_diarization_workspace(
    recording_id: uuid.UUID,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> RecordingDiarizationWorkspaceResponse:
    return diarization_service.get_recording_diarization_workspace_for_admin(
        db,
        admin_user=admin_user,
        recording_id=recording_id,
        settings=settings,
    )


@router.get(
    "/diarization-jobs/{job_id}",
    response_model=SpeakerDiarizationJobResponse,
)
def get_diarization_job_status(
    job_id: uuid.UUID,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> SpeakerDiarizationJobResponse:
    return diarization_service.get_diarization_job_status_for_admin(
        db, admin_user=admin_user, job_id=job_id
    )


@router.post(
    "/diarization-jobs/{job_id}/retry",
    response_model=SpeakerDiarizationJobResponse,
)
def retry_diarization_job(
    job_id: uuid.UUID,
    request: Request,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> SpeakerDiarizationJobResponse:
    return diarization_service.retry_diarization_job_for_admin(
        db,
        admin_user=admin_user,
        job_id=job_id,
        ip_address=get_client_ip(request),
        user_agent=get_user_agent(request),
    )


@router.get(
    "/recordings/{recording_id}/speakers",
    response_model=list[DetectedSpeakerResponse],
)
def get_detected_speakers(
    recording_id: uuid.UUID,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> list[DetectedSpeakerResponse]:
    return diarization_service.list_detected_speakers_for_admin(
        db, admin_user=admin_user, recording_id=recording_id
    )


@router.get(
    "/recordings/{recording_id}/speakers/intervals",
    response_model=list[SpeakerIntervalResponse],
)
def get_speaker_intervals(
    recording_id: uuid.UUID,
    timeline_kind: str | None = Query(default=None, pattern="^(REGULAR|EXCLUSIVE)$"),
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> list[SpeakerIntervalResponse]:
    return diarization_service.list_speaker_intervals_for_admin(
        db,
        admin_user=admin_user,
        recording_id=recording_id,
        timeline_kind=timeline_kind,
    )


@router.get(
    "/recordings/{recording_id}/diarization/transcript",
    response_model=SpeakerDiarizationResultResponse,
)
def get_speaker_attributed_transcript(
    recording_id: uuid.UUID,
    speaker_label: str | None = Query(default=None, max_length=64),
    search: str | None = Query(default=None, max_length=120),
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> SpeakerDiarizationResultResponse:
    return diarization_service.get_speaker_attributed_transcript_for_admin(
        db,
        admin_user=admin_user,
        recording_id=recording_id,
        speaker_label=speaker_label,
        search=search,
    )


@router.post(
    "/recordings/{recording_id}/diarization/realign",
    response_model=SpeakerDiarizationResultResponse,
)
def realign_speaker_transcript(
    recording_id: uuid.UUID,
    request: Request,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> SpeakerDiarizationResultResponse:
    return diarization_service.realign_existing_diarization_for_admin(
        db,
        admin_user=admin_user,
        recording_id=recording_id,
        ip_address=get_client_ip(request),
        user_agent=get_user_agent(request),
    )


@router.patch(
    "/recordings/{recording_id}/speakers/{speaker_id}",
    response_model=DetectedSpeakerResponse,
)
def update_speaker_role_and_label(
    recording_id: uuid.UUID,
    speaker_id: uuid.UUID,
    payload: SpeakerAttributionUpdateRequest,
    request: Request,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> DetectedSpeakerResponse:
    return diarization_service.update_speaker_attribution_for_admin(
        db,
        admin_user=admin_user,
        recording_id=recording_id,
        speaker_id=speaker_id,
        payload=payload,
        ip_address=get_client_ip(request),
        user_agent=get_user_agent(request),
    )


@router.get("/recordings/{recording_id}/diarization/export")
def export_speaker_attributed_transcript(
    recording_id: uuid.UUID,
    request: Request,
    format: str = Query(default="txt", pattern="^(txt|srt|vtt)$"),
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Response:
    payload, media_type, filename = diarization_service.export_speaker_transcript_for_admin(
        db,
        admin_user=admin_user,
        recording_id=recording_id,
        export_format=format,
        ip_address=get_client_ip(request),
        user_agent=get_user_agent(request),
    )
    return Response(
        content=payload.encode("utf-8"),
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


# ---------------------------------------------------------------------------
# Phase 6.3: Local Qwen3 Contextual Conversation Analysis & Human Review
# ---------------------------------------------------------------------------


@router.get("/analysis/health", response_model=OllamaHealthResponse)
def get_local_analysis_health(
    admin_user: User = Depends(require_admin),
    settings: Settings = Depends(get_settings),
) -> OllamaHealthResponse:
    _ = admin_user
    return analysis_service.check_ollama_health_for_admin(settings=settings)


@router.get(
    "/recordings/{recording_id}/analysis",
    response_model=RecordingAnalysisWorkspaceResponse,
)
def get_recording_analysis_workspace(
    recording_id: uuid.UUID,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> RecordingAnalysisWorkspaceResponse:
    return analysis_service.get_recording_analysis_workspace_for_admin(
        db,
        admin_user=admin_user,
        recording_id=recording_id,
        settings=settings,
    )


@router.post(
    "/recordings/{recording_id}/analysis/jobs",
    response_model=ConversationAnalysisJobResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def start_conversation_analysis_job(
    recording_id: uuid.UUID,
    request: Request,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ConversationAnalysisJobResponse:
    return analysis_service.enqueue_analysis_job_for_admin(
        db,
        admin_user=admin_user,
        recording_id=recording_id,
        settings=settings,
        ip_address=get_client_ip(request),
        user_agent=get_user_agent(request),
    )


@router.get(
    "/analysis-jobs/{job_id}",
    response_model=ConversationAnalysisJobResponse,
)
def get_conversation_analysis_job_status(
    job_id: uuid.UUID,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> ConversationAnalysisJobResponse:
    return analysis_service.get_analysis_job_status_for_admin(
        db, admin_user=admin_user, job_id=job_id
    )


@router.post(
    "/analysis-jobs/{job_id}/retry",
    response_model=ConversationAnalysisJobResponse,
)
def retry_conversation_analysis_job(
    job_id: uuid.UUID,
    request: Request,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ConversationAnalysisJobResponse:
    return analysis_service.retry_analysis_job_for_admin(
        db,
        admin_user=admin_user,
        job_id=job_id,
        settings=settings,
        ip_address=get_client_ip(request),
        user_agent=get_user_agent(request),
    )


@router.patch(
    "/recordings/{recording_id}/analysis/findings/{finding_id}",
    response_model=ConversationAnalysisFindingResponse,
)
def review_conversation_analysis_finding(
    recording_id: uuid.UUID,
    finding_id: uuid.UUID,
    payload: FindingReviewUpdateRequest,
    request: Request,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> ConversationAnalysisFindingResponse:
    return analysis_service.review_analysis_finding_for_admin(
        db,
        admin_user=admin_user,
        recording_id=recording_id,
        finding_id=finding_id,
        payload=payload,
        ip_address=get_client_ip(request),
        user_agent=get_user_agent(request),
    )


@router.get(
    "/recordings/{recording_id}/transcript/corrections",
    response_model=list[TranscriptCorrectionResponse],
)
def list_transcript_corrections(
    recording_id: uuid.UUID,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> list[TranscriptCorrectionResponse]:
    return analysis_service.list_transcript_corrections_for_admin(
        db, admin_user=admin_user, recording_id=recording_id
    )


@router.post(
    "/recordings/{recording_id}/transcript/corrections",
    response_model=TranscriptCorrectionResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_transcript_correction(
    recording_id: uuid.UUID,
    payload: TranscriptCorrectionCreateRequest,
    request: Request,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> TranscriptCorrectionResponse:
    return analysis_service.add_transcript_correction_for_admin(
        db,
        admin_user=admin_user,
        recording_id=recording_id,
        payload=payload,
        ip_address=get_client_ip(request),
        user_agent=get_user_agent(request),
    )


# ---------------------------------------------------------------------------
# Phase 6.4: Database-Grounded Property Price Verification & Audit Review
# ---------------------------------------------------------------------------


@router.get(
    "/recordings/{recording_id}/price-verification",
    response_model=RecordingPriceVerificationWorkspaceResponse,
)
def get_recording_price_verification_workspace(
    recording_id: uuid.UUID,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> RecordingPriceVerificationWorkspaceResponse:
    return price_verification_service.get_price_verification_workspace_for_admin(
        db,
        admin_user=admin_user,
        recording_id=recording_id,
        settings=settings,
    )


@router.post(
    "/recordings/{recording_id}/price-verification/jobs",
    response_model=PropertyPriceVerificationJobResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def start_recording_price_verification(
    recording_id: uuid.UUID,
    request: Request,
    payload: PriceVerificationStartRequest | None = Body(default=None),
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> PropertyPriceVerificationJobResponse:
    req = payload or PriceVerificationStartRequest()
    return price_verification_service.start_price_verification_for_admin(
        db,
        admin_user=admin_user,
        recording_id=recording_id,
        payload=req,
        settings=settings,
        ip_address=get_client_ip(request),
        user_agent=get_user_agent(request),
    )


@router.post(
    "/recordings/{recording_id}/price-verification/property-match",
    response_model=PriceVerificationResultResponse,
)
def confirm_recording_property_match(
    recording_id: uuid.UUID,
    payload: PropertyMatchConfirmRequest,
    request: Request,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> PriceVerificationResultResponse:
    return price_verification_service.confirm_property_match_for_admin(
        db,
        admin_user=admin_user,
        recording_id=recording_id,
        payload=payload,
        settings=settings,
        ip_address=get_client_ip(request),
        user_agent=get_user_agent(request),
    )


@router.patch(
    "/recordings/{recording_id}/price-verification/statements/{statement_id}",
    response_model=PriceVerificationResultResponse,
)
def correct_extracted_monetary_statement(
    recording_id: uuid.UUID,
    statement_id: uuid.UUID,
    payload: MonetaryStatementCorrectionRequest,
    request: Request,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> PriceVerificationResultResponse:
    return price_verification_service.correct_monetary_statement_for_admin(
        db,
        admin_user=admin_user,
        recording_id=recording_id,
        statement_id=statement_id,
        payload=payload,
        settings=settings,
        ip_address=get_client_ip(request),
        user_agent=get_user_agent(request),
    )


@router.patch(
    "/recordings/{recording_id}/price-verification/findings/{finding_id}",
    response_model=PriceVerificationFindingResponse,
)
def review_price_verification_finding(
    recording_id: uuid.UUID,
    finding_id: uuid.UUID,
    payload: PriceFindingReviewUpdateRequest,
    request: Request,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> PriceVerificationFindingResponse:
    return price_verification_service.review_price_finding_for_admin(
        db,
        admin_user=admin_user,
        recording_id=recording_id,
        finding_id=finding_id,
        payload=payload,
        ip_address=get_client_ip(request),
        user_agent=get_user_agent(request),
    )


@router.get(
    "/price-verification-jobs/{job_id}",
    response_model=PropertyPriceVerificationJobResponse,
)
def get_price_verification_job_status(
    job_id: uuid.UUID,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> PropertyPriceVerificationJobResponse:
    return price_verification_service.get_price_verification_job_for_admin(
        db, admin_user=admin_user, job_id=job_id
    )


@router.post(
    "/price-verification-jobs/{job_id}/retry",
    response_model=PropertyPriceVerificationJobResponse,
)
def retry_price_verification_job(
    job_id: uuid.UUID,
    request: Request,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> PropertyPriceVerificationJobResponse:
    return price_verification_service.retry_price_verification_job_for_admin(
        db,
        admin_user=admin_user,
        job_id=job_id,
        ip_address=get_client_ip(request),
        user_agent=get_user_agent(request),
    )
