"""Administrator-only Phase 6.1 AI Audio Transcription endpoints."""

from __future__ import annotations

import uuid
from datetime import datetime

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
from app.modules.transcription import service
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
