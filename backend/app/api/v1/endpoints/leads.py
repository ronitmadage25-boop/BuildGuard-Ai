"""Sales leads, assignment, status, and follow-up activity API endpoints."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.modules.crm import repository, service
from app.modules.crm.schemas import (
    LeadActivityCreateRequest,
    LeadActivityResponse,
    LeadAssignRequest,
    LeadCreateRequest,
    LeadDetailResponse,
    LeadPriority,
    LeadResponse,
    LeadStatus,
    LeadUpdateRequest,
    PaginatedLeadsResponse,
)
from app.modules.identity.dependencies import (
    get_client_ip,
    get_current_active_user,
    get_user_agent,
    require_admin,
)
from app.modules.identity.models import User

router = APIRouter(prefix="/leads", tags=["leads"])


@router.post("", response_model=LeadResponse, status_code=status.HTTP_201_CREATED)
def create_lead(
    payload: LeadCreateRequest,
    request: Request,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> LeadResponse:
    lead = service.create_lead(
        db,
        actor_user=current_user,
        payload=payload,
        ip_address=get_client_ip(request),
        user_agent=get_user_agent(request),
    )
    return LeadResponse.model_validate(lead)


@router.get("", response_model=PaginatedLeadsResponse)
def list_leads(
    status_filter: LeadStatus | None = Query(default=None, alias="status"),
    priority: LeadPriority | None = Query(default=None),
    assigned_to_user_id: uuid.UUID | None = Query(default=None),
    project_id: uuid.UUID | None = Query(default=None),
    follow_up_before: datetime | None = Query(default=None),
    follow_up_after: datetime | None = Query(default=None),
    search: str | None = Query(default=None),
    sort_by: Literal["newest", "follow_up_asc", "priority_desc"] = Query(
        default="newest"
    ),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> PaginatedLeadsResponse:
    items, total = repository.list_leads(
        db,
        company_id=current_user.company_id,
        is_admin=current_user.role.name == "ADMIN",
        user_id=current_user.id,
        status_filter=status_filter,
        priority=priority,
        assigned_to_user_id=assigned_to_user_id,
        project_id=project_id,
        follow_up_before=follow_up_before,
        follow_up_after=follow_up_after,
        search=search,
        sort_by=sort_by,
        page=page,
        page_size=page_size,
    )
    return PaginatedLeadsResponse(
        items=[LeadResponse.model_validate(item) for item in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/{lead_id}", response_model=LeadDetailResponse)
def get_lead(
    lead_id: uuid.UUID,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> LeadDetailResponse:
    lead = repository.get_lead_for_user(
        db,
        company_id=current_user.company_id,
        lead_id=lead_id,
        is_admin=current_user.role.name == "ADMIN",
        user_id=current_user.id,
        include_details=True,
    )
    if lead is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Lead not found."
        )
    return LeadDetailResponse.model_validate(lead)


@router.patch("/{lead_id}/assign", response_model=LeadResponse)
def assign_lead(
    lead_id: uuid.UUID,
    payload: LeadAssignRequest,
    request: Request,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> LeadResponse:
    lead = service.assign_lead(
        db,
        admin_user=admin_user,
        lead_id=lead_id,
        payload=payload,
        ip_address=get_client_ip(request),
        user_agent=get_user_agent(request),
    )
    return LeadResponse.model_validate(lead)


@router.patch("/{lead_id}", response_model=LeadResponse)
def update_lead(
    lead_id: uuid.UUID,
    payload: LeadUpdateRequest,
    request: Request,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> LeadResponse:
    lead = service.update_lead(
        db,
        current_user=current_user,
        lead_id=lead_id,
        payload=payload,
        ip_address=get_client_ip(request),
        user_agent=get_user_agent(request),
    )
    return LeadResponse.model_validate(lead)


@router.post(
    "/{lead_id}/activities",
    response_model=LeadActivityResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_lead_activity(
    lead_id: uuid.UUID,
    payload: LeadActivityCreateRequest,
    request: Request,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> LeadActivityResponse:
    activity = service.add_lead_activity(
        db,
        current_user=current_user,
        lead_id=lead_id,
        payload=payload,
        ip_address=get_client_ip(request),
        user_agent=get_user_agent(request),
    )
    return LeadActivityResponse.model_validate(activity)
