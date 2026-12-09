"""Business calling, office network verification, webhooks, and recording playback endpoints."""

from __future__ import annotations

import json
import uuid
from datetime import datetime
from typing import Any
from urllib.parse import parse_qs

import httpx
from fastapi import (
    APIRouter,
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
from app.modules.calling import service
from app.modules.calling.provider import WebhookAuthError
from app.modules.calling.schemas import (
    BusinessCallInitiateRequest,
    BusinessCallResponse,
    CallingEligibilityResponse,
    CallingSummaryResponse,
    CallRecordingDeleteRequest,
    CallRecordingSummaryResponse,
    DeviceCallStateUpdateRequest,
    DeviceRecordingUploadResponse,
    OfficeNetworkCreateRequest,
    OfficeNetworkListResponse,
    OfficeNetworkResponse,
    OfficeNetworkUpdateRequest,
    PaginatedBusinessCallsResponse,
    RetentionPurgeResponse,
    TelephonyConfigResponse,
    TelephonyConfigUpdateRequest,
    WebhookProcessResponse,
)
from app.modules.identity.dependencies import (
    get_client_ip,
    get_current_active_user,
    get_user_agent,
    require_admin,
)
from app.modules.identity.models import User

router = APIRouter(prefix="/calling", tags=["calling"])


def get_telephony_http_client() -> httpx.Client | None:
    """Dependency hook allowing tests to inject an httpx.MockTransport client safely."""
    return None


def get_allow_insecure_test_recording_hosts() -> bool:
    """Dependency hook disabled outside isolated test overrides."""
    return False


# ---------------------------------------------------------------------------
# Authorized Office Network Management (Admin Only)
# ---------------------------------------------------------------------------


@router.get("/networks", response_model=OfficeNetworkListResponse)
def list_office_networks(
    request: Request,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> OfficeNetworkListResponse:
    return service.list_office_networks_with_context(
        db, admin_user=admin_user, request=request, settings=settings
    )


@router.post(
    "/networks",
    response_model=OfficeNetworkResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_office_network(
    payload: OfficeNetworkCreateRequest,
    request: Request,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> OfficeNetworkResponse:
    row = service.create_office_network(
        db,
        admin_user=admin_user,
        payload=payload,
        ip_address=get_client_ip(request),
        user_agent=get_user_agent(request),
    )
    return OfficeNetworkResponse.model_validate(row)


@router.patch("/networks/{network_id}", response_model=OfficeNetworkResponse)
def update_office_network(
    network_id: uuid.UUID,
    payload: OfficeNetworkUpdateRequest,
    request: Request,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> OfficeNetworkResponse:
    row = service.update_office_network(
        db,
        admin_user=admin_user,
        network_id=network_id,
        payload=payload,
        ip_address=get_client_ip(request),
        user_agent=get_user_agent(request),
    )
    return OfficeNetworkResponse.model_validate(row)


@router.delete("/networks/{network_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_office_network(
    network_id: uuid.UUID,
    request: Request,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Response:
    service.delete_office_network(
        db,
        admin_user=admin_user,
        network_id=network_id,
        ip_address=get_client_ip(request),
        user_agent=get_user_agent(request),
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------------------------------------------------------------------------
# Company Telephony Config Reference (Admin Only, Zero Secrets Exposed)
# ---------------------------------------------------------------------------


@router.get("/config", response_model=TelephonyConfigResponse)
def get_telephony_config(
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> TelephonyConfigResponse:
    return service.get_telephony_config_response(
        db, company_id=admin_user.company_id, settings=settings
    )


@router.put("/config", response_model=TelephonyConfigResponse)
def update_telephony_config(
    payload: TelephonyConfigUpdateRequest,
    request: Request,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> TelephonyConfigResponse:
    return service.upsert_telephony_config(
        db,
        admin_user=admin_user,
        payload=payload,
        settings=settings,
        ip_address=get_client_ip(request),
        user_agent=get_user_agent(request),
    )


# ---------------------------------------------------------------------------
# Calling Eligibility & Call Initiation (Authorized Office Network Required)
# ---------------------------------------------------------------------------


@router.get("/eligibility", response_model=CallingEligibilityResponse)
def check_calling_eligibility(
    request: Request,
    customer_id: uuid.UUID | None = Query(default=None),
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> CallingEligibilityResponse:
    return service.evaluate_calling_eligibility(
        db,
        current_user=current_user,
        request=request,
        settings=settings,
        customer_id=customer_id,
    )


@router.post(
    "/calls",
    response_model=BusinessCallResponse,
    status_code=status.HTTP_201_CREATED,
)
def initiate_business_call(
    payload: BusinessCallInitiateRequest,
    request: Request,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    http_client: httpx.Client | None = Depends(get_telephony_http_client),
) -> BusinessCallResponse:
    return service.initiate_business_call(
        db,
        current_user=current_user,
        payload=payload,
        request=request,
        settings=settings,
        http_client=http_client,
    )


# ---------------------------------------------------------------------------
# Call History & Synchronization
# ---------------------------------------------------------------------------


@router.get("/calls/my", response_model=PaginatedBusinessCallsResponse)
def list_my_business_calls(
    customer_id: uuid.UUID | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    recording_status: str | None = Query(default=None),
    search: str | None = Query(default=None),
    date_from: datetime | None = Query(default=None),
    date_to: datetime | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> PaginatedBusinessCallsResponse:
    items, total = service.list_calls_paginated(
        db,
        company_id=current_user.company_id,
        employee_id=current_user.id,
        customer_id=customer_id,
        status_filter=status_filter,
        recording_status=recording_status,
        date_from=date_from,
        date_to=date_to,
        search=search,
        page=page,
        page_size=page_size,
    )
    return PaginatedBusinessCallsResponse(
        items=items, total=total, page=page, page_size=page_size
    )


@router.get("/summary", response_model=CallingSummaryResponse)
def get_company_calling_summary(
    employee_id: uuid.UUID | None = Query(default=None),
    customer_id: uuid.UUID | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    recording_status: str | None = Query(default=None),
    is_simulated: bool | None = Query(default=None),
    search: str | None = Query(default=None),
    date_from: datetime | None = Query(default=None),
    date_to: datetime | None = Query(default=None),
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> CallingSummaryResponse:
    return service.get_calling_summary(
        db,
        company_id=admin_user.company_id,
        employee_id=employee_id,
        customer_id=customer_id,
        status_filter=status_filter,
        recording_status=recording_status,
        is_simulated=is_simulated,
        date_from=date_from,
        date_to=date_to,
        search=search,
    )


@router.get("/calls", response_model=PaginatedBusinessCallsResponse)
def list_company_business_calls(
    employee_id: uuid.UUID | None = Query(default=None),
    customer_id: uuid.UUID | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    recording_status: str | None = Query(default=None),
    is_simulated: bool | None = Query(default=None),
    search: str | None = Query(default=None),
    date_from: datetime | None = Query(default=None),
    date_to: datetime | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> PaginatedBusinessCallsResponse:
    items, total = service.list_calls_paginated(
        db,
        company_id=admin_user.company_id,
        employee_id=employee_id,
        customer_id=customer_id,
        status_filter=status_filter,
        recording_status=recording_status,
        is_simulated=is_simulated,
        date_from=date_from,
        date_to=date_to,
        search=search,
        page=page,
        page_size=page_size,
    )
    return PaginatedBusinessCallsResponse(
        items=items, total=total, page=page, page_size=page_size
    )


@router.get("/calls/{call_id}", response_model=BusinessCallResponse)
def get_business_call(
    call_id: uuid.UUID,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> BusinessCallResponse:
    return service.get_call_detail_response(
        db, current_user=current_user, call_id=call_id
    )


@router.post("/calls/{call_id}/sync", response_model=BusinessCallResponse)
def sync_business_call(
    call_id: uuid.UUID,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    http_client: httpx.Client | None = Depends(get_telephony_http_client),
    allow_insecure_hosts: bool = Depends(get_allow_insecure_test_recording_hosts),
) -> BusinessCallResponse:
    return service.sync_call_from_provider(
        db,
        current_user=current_user,
        call_id=call_id,
        settings=settings,
        http_client=http_client,
        allow_insecure_test_hosts=allow_insecure_hosts,
    )


@router.post("/calls/{call_id}/device-state", response_model=BusinessCallResponse)
def report_device_call_state(
    call_id: uuid.UUID,
    payload: DeviceCallStateUpdateRequest,
    request: Request,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> BusinessCallResponse:
    return service.update_device_call_state(
        db,
        current_user=current_user,
        call_id=call_id,
        payload=payload,
        settings=settings,
        ip_address=get_client_ip(request),
        user_agent=get_user_agent(request),
    )


@router.post(
    "/calls/{call_id}/device-recording",
    response_model=DeviceRecordingUploadResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_device_call_recording(
    call_id: uuid.UUID,
    request: Request,
    audio_file: UploadFile = File(...),
    consent_confirmed: bool = Form(...),
    sha256_checksum: str | None = Form(default=None),
    recorded_at: datetime | None = Form(default=None),
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> DeviceRecordingUploadResponse:
    max_allowed = min(
        max(1, settings.recording_max_size_bytes),
        max(1, settings.max_audio_upload_mb) * 1024 * 1024,
    )
    chunks: list[bytes] = []
    total_read = 0
    try:
        while True:
            chunk = await audio_file.read(1024 * 1024)
            if not chunk:
                break
            total_read += len(chunk)
            if total_read > max_allowed:
                raise HTTPException(
                    status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                    detail="Audio recording exceeds maximum configured upload size.",
                )
            chunks.append(chunk)
    finally:
        await audio_file.close()

    return service.upload_authorized_device_recording(
        db,
        current_user=current_user,
        call_id=call_id,
        settings=settings,
        file_bytes=b"".join(chunks),
        original_filename=audio_file.filename,
        declared_mime=audio_file.content_type,
        consent_confirmed=consent_confirmed,
        expected_sha256=sha256_checksum,
        recorded_at=recorded_at,
        ip_address=get_client_ip(request),
        user_agent=get_user_agent(request),
    )


# ---------------------------------------------------------------------------
# Authorized Recording Metadata, Playback, Retry & Retention (Admin Only)
# ---------------------------------------------------------------------------


@router.get(
    "/calls/{call_id}/recording",
    response_model=CallRecordingSummaryResponse,
)
def get_call_recording_metadata(
    call_id: uuid.UUID,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> CallRecordingSummaryResponse:
    return service.get_recording_metadata_for_admin(
        db, admin_user=admin_user, call_id=call_id
    )


@router.get("/calls/{call_id}/recording/stream")
def stream_call_recording(
    call_id: uuid.UUID,
    request: Request,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Response:
    rec, content = service.load_recording_bytes_for_admin(
        db,
        admin_user=admin_user,
        call_id=call_id,
        settings=settings,
        ip_address=get_client_ip(request),
        user_agent=get_user_agent(request),
    )
    return build_audio_range_response(
        content=content,
        media_type=rec.mime_type or "audio/mpeg",
        filename=f"recording_{call_id}",
        request=request,
    )


@router.post(
    "/calls/{call_id}/recording/retry-download",
    response_model=CallRecordingSummaryResponse,
)
def retry_call_recording_download(
    call_id: uuid.UUID,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    http_client: httpx.Client | None = Depends(get_telephony_http_client),
    allow_insecure_hosts: bool = Depends(get_allow_insecure_test_recording_hosts),
) -> CallRecordingSummaryResponse:
    return service.retry_recording_download_for_admin(
        db,
        admin_user=admin_user,
        call_id=call_id,
        settings=settings,
        http_client=http_client,
        allow_insecure_test_hosts=allow_insecure_hosts,
    )


@router.delete(
    "/calls/{call_id}/recording",
    response_model=CallRecordingSummaryResponse,
)
def delete_call_recording(
    call_id: uuid.UUID,
    payload: CallRecordingDeleteRequest,
    request: Request,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> CallRecordingSummaryResponse:
    return service.delete_recording_by_admin(
        db,
        admin_user=admin_user,
        call_id=call_id,
        reason=payload.reason,
        settings=settings,
        ip_address=get_client_ip(request),
        user_agent=get_user_agent(request),
    )


@router.post(
    "/recordings/purge-expired",
    response_model=RetentionPurgeResponse,
)
def purge_expired_call_recordings(
    request: Request,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> RetentionPurgeResponse:
    purged, checked_before = service.purge_expired_recordings(
        db,
        admin_user=admin_user,
        settings=settings,
        ip_address=get_client_ip(request),
        user_agent=get_user_agent(request),
    )
    return RetentionPurgeResponse(purged_count=purged, checked_before=checked_before)


# ---------------------------------------------------------------------------
# Provider Webhook Callbacks (Exotel)
# ---------------------------------------------------------------------------


async def _parse_webhook_payload(request: Request) -> tuple[bytes, dict[str, Any]]:
    raw_body = await request.body()
    content_type = request.headers.get("content-type", "").lower()

    if "application/json" in content_type or raw_body.lstrip().startswith(b"{"):
        try:
            decoded = json.loads(raw_body.decode("utf-8"))
            if isinstance(decoded, dict):
                return raw_body, decoded
        except (ValueError, UnicodeDecodeError) as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Malformed JSON webhook payload.",
            ) from exc

    if "application/x-www-form-urlencoded" in content_type:
        parsed_qs = parse_qs(raw_body.decode("utf-8", errors="ignore"), keep_blank_values=True)
        return raw_body, {k: (v[0] if len(v) == 1 else v) for k, v in parsed_qs.items()}

    if "multipart/form-data" in content_type:
        form = await request.form()
        return raw_body, {k: v for k, v in form.items()}

    return raw_body, {}


@router.post("/webhooks/exotel", response_model=WebhookProcessResponse)
async def handle_exotel_webhook(
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    http_client: httpx.Client | None = Depends(get_telephony_http_client),
    allow_insecure_hosts: bool = Depends(get_allow_insecure_test_recording_hosts),
) -> WebhookProcessResponse:
    raw_body, payload = await _parse_webhook_payload(request)
    try:
        return service.process_exotel_webhook(
            db,
            raw_body=raw_body,
            payload=payload,
            request=request,
            settings=settings,
            http_client=http_client,
            allow_insecure_test_hosts=allow_insecure_hosts,
        )
    except WebhookAuthError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
