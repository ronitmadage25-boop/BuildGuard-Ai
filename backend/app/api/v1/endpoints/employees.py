"""Admin-only company-isolated employee management endpoints."""

from __future__ import annotations

import uuid
from typing import Literal

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.modules.identity import service
from app.modules.identity.dependencies import (
    get_client_ip,
    get_user_agent,
    require_admin,
)
from app.modules.identity.models import User
from app.modules.identity.schemas import (
    ActivationTokenIssueResponse,
    EmployeeCreateRequest,
    EmployeeCreateResponse,
    EmployeeItemResponse,
    EmployeePhoneUpdateRequest,
    EmployeeStatusUpdateRequest,
    MessageResponse,
)

router = APIRouter(prefix="/employees", tags=["employees"])


@router.post(
    "",
    response_model=EmployeeCreateResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_employee(
    payload: EmployeeCreateRequest,
    request: Request,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> EmployeeCreateResponse:
    """Create a pending employee account scoped strictly to the admin's company."""
    return service.create_employee(
        db,
        admin_user=admin_user,
        payload=payload,
        ip_address=get_client_ip(request),
        user_agent=get_user_agent(request),
        settings=settings,
    )


@router.get("", response_model=list[EmployeeItemResponse])
def list_employees(
    status_filter: Literal["PENDING_ACTIVATION", "ACTIVE", "DISABLED"] | None = Query(
        default=None, alias="status"
    ),
    role_filter: Literal["ADMIN", "SALESPERSON"] | None = Query(
        default=None, alias="role"
    ),
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> list[EmployeeItemResponse]:
    """List employees belonging strictly to the authenticated admin's company."""
    return service.list_company_employees(
        db,
        admin_user=admin_user,
        status_filter=status_filter,
        role_filter=role_filter,
    )


@router.patch("/{employee_id}/status", response_model=EmployeeItemResponse)
def update_employee_status(
    employee_id: uuid.UUID,
    payload: EmployeeStatusUpdateRequest,
    request: Request,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> EmployeeItemResponse:
    """Activate or deactivate an employee inside the authenticated admin's company."""
    return service.update_employee_status(
        db,
        admin_user=admin_user,
        employee_id=employee_id,
        payload=payload,
        ip_address=get_client_ip(request),
        user_agent=get_user_agent(request),
    )


@router.patch("/{employee_id}/phone", response_model=EmployeeItemResponse)
def update_employee_phone(
    employee_id: uuid.UUID,
    payload: EmployeePhoneUpdateRequest,
    request: Request,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> EmployeeItemResponse:
    """Update an employee's registered mobile number for Click-to-Call dialing."""
    return service.update_employee_phone(
        db,
        admin_user=admin_user,
        employee_id=employee_id,
        payload=payload,
        ip_address=get_client_ip(request),
        user_agent=get_user_agent(request),
    )


@router.post(
    "/{employee_id}/activation-token/regenerate",
    response_model=ActivationTokenIssueResponse,
)
def regenerate_activation_token(
    employee_id: uuid.UUID,
    request: Request,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ActivationTokenIssueResponse:
    """Revoke prior pending activation links and issue a new single-use activation token."""
    return service.regenerate_employee_activation_token(
        db,
        admin_user=admin_user,
        employee_id=employee_id,
        ip_address=get_client_ip(request),
        user_agent=get_user_agent(request),
        settings=settings,
    )


@router.post(
    "/{employee_id}/activation-token/revoke",
    response_model=MessageResponse,
)
def revoke_activation_token(
    employee_id: uuid.UUID,
    request: Request,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> MessageResponse:
    """Revoke all unused activation links for a pending employee account."""
    service.revoke_employee_activation_tokens(
        db,
        admin_user=admin_user,
        employee_id=employee_id,
        ip_address=get_client_ip(request),
        user_agent=get_user_agent(request),
    )
    return MessageResponse(message="Pending activation tokens revoked.")
