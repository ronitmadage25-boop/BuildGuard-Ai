"""Construction milestones, progress updates, approval, and secure image upload endpoints."""

from __future__ import annotations

import uuid
from typing import Literal

from fastapi import APIRouter, Depends, File, Query, Request, Response, UploadFile, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.modules.construction import service
from app.modules.construction.schemas import (
    ConstructionMediaResponse,
    ConstructionUpdateCreateRequest,
    ConstructionUpdateResponse,
    ConstructionUpdateReviewRequest,
    MilestoneCreateRequest,
    MilestoneResponse,
    MilestoneUpdateRequest,
)
from app.modules.identity.dependencies import (
    get_client_ip,
    get_current_active_user,
    get_user_agent,
    require_admin,
)
from app.modules.identity.models import User

router = APIRouter(prefix="/construction", tags=["construction"])


@router.post(
    "/milestones",
    response_model=MilestoneResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_milestone(
    payload: MilestoneCreateRequest,
    request: Request,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> MilestoneResponse:
    row = service.create_milestone(
        db,
        admin_user=admin_user,
        payload=payload,
        ip_address=get_client_ip(request),
        user_agent=get_user_agent(request),
    )
    return MilestoneResponse.model_validate(row)


@router.patch("/milestones/{milestone_id}", response_model=MilestoneResponse)
def update_milestone(
    milestone_id: uuid.UUID,
    payload: MilestoneUpdateRequest,
    request: Request,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> MilestoneResponse:
    row = service.update_milestone(
        db,
        admin_user=admin_user,
        milestone_id=milestone_id,
        payload=payload,
        ip_address=get_client_ip(request),
        user_agent=get_user_agent(request),
    )
    return MilestoneResponse.model_validate(row)


@router.get("/milestones", response_model=list[MilestoneResponse])
def list_milestones(
    project_id: uuid.UUID = Query(...),
    wing_id: uuid.UUID | None = Query(default=None),
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> list[MilestoneResponse]:
    rows = service.list_milestones(
        db, current_user=current_user, project_id=project_id, wing_id=wing_id
    )
    return [MilestoneResponse.model_validate(r) for r in rows]


@router.post(
    "/updates",
    response_model=ConstructionUpdateResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_update(
    payload: ConstructionUpdateCreateRequest,
    request: Request,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> ConstructionUpdateResponse:
    row = service.create_construction_update(
        db,
        current_user=current_user,
        payload=payload,
        ip_address=get_client_ip(request),
        user_agent=get_user_agent(request),
    )
    return ConstructionUpdateResponse.model_validate(row)


@router.get("/updates", response_model=list[ConstructionUpdateResponse])
def list_updates(
    project_id: uuid.UUID | None = Query(default=None),
    wing_id: uuid.UUID | None = Query(default=None),
    approval_status: Literal["PENDING_APPROVAL", "APPROVED", "REJECTED"] | None = Query(
        default=None
    ),
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> list[ConstructionUpdateResponse]:
    rows = service.list_construction_updates(
        db,
        current_user=current_user,
        project_id=project_id,
        wing_id=wing_id,
        approval_status=approval_status,
    )
    return [ConstructionUpdateResponse.model_validate(r) for r in rows]


@router.post(
    "/updates/{update_id}/approve",
    response_model=ConstructionUpdateResponse,
)
def approve_update(
    update_id: uuid.UUID,
    payload: ConstructionUpdateReviewRequest,
    request: Request,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> ConstructionUpdateResponse:
    row = service.review_construction_update(
        db,
        admin_user=admin_user,
        update_id=update_id,
        approve=True,
        payload=payload,
        ip_address=get_client_ip(request),
        user_agent=get_user_agent(request),
    )
    return ConstructionUpdateResponse.model_validate(row)


@router.post(
    "/updates/{update_id}/reject",
    response_model=ConstructionUpdateResponse,
)
def reject_update(
    update_id: uuid.UUID,
    payload: ConstructionUpdateReviewRequest,
    request: Request,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> ConstructionUpdateResponse:
    row = service.review_construction_update(
        db,
        admin_user=admin_user,
        update_id=update_id,
        approve=False,
        payload=payload,
        ip_address=get_client_ip(request),
        user_agent=get_user_agent(request),
    )
    return ConstructionUpdateResponse.model_validate(row)


@router.post(
    "/updates/{update_id}/media",
    response_model=ConstructionMediaResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_media(
    update_id: uuid.UUID,
    request: Request,
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ConstructionMediaResponse:
    content = await file.read(settings.max_upload_size_bytes + 1)
    media = service.upload_construction_media(
        db,
        current_user=current_user,
        update_id=update_id,
        original_filename=file.filename or "upload.jpg",
        declared_mime=file.content_type,
        content=content,
        settings=settings,
        ip_address=get_client_ip(request),
        user_agent=get_user_agent(request),
    )
    return ConstructionMediaResponse.model_validate(media)


@router.get("/media/{media_id}/download")
def download_media(
    media_id: uuid.UUID,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Response:
    media, content = service.load_authorized_construction_media(
        db,
        current_user=current_user,
        media_id=media_id,
        settings=settings,
    )
    return Response(
        content=content,
        media_type=media.mime_type,
        headers={
            "Content-Disposition": f'inline; filename="{media.original_filename}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, max-age=300",
        },
    )
