"""Customer identity & requirements management API endpoints."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.modules.crm import repository, service
from app.modules.crm.schemas import (
    CustomerCreateRequest,
    CustomerResponse,
    CustomerUpdateRequest,
    PaginatedCustomersResponse,
)
from app.modules.identity.dependencies import (
    get_client_ip,
    get_current_active_user,
    get_user_agent,
    require_admin,
)
from app.modules.identity.models import User

router = APIRouter(prefix="/customers", tags=["customers"])


@router.post("", response_model=CustomerResponse, status_code=status.HTTP_201_CREATED)
def create_customer(
    payload: CustomerCreateRequest,
    request: Request,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> CustomerResponse:
    customer = service.create_customer(
        db,
        admin_user=admin_user,
        payload=payload,
        ip_address=get_client_ip(request),
        user_agent=get_user_agent(request),
    )
    return CustomerResponse.model_validate(customer)


@router.get("", response_model=PaginatedCustomersResponse)
def list_customers(
    source: str | None = Query(default=None),
    search: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> PaginatedCustomersResponse:
    items, total = repository.list_customers(
        db,
        company_id=current_user.company_id,
        is_admin=current_user.role.name == "ADMIN",
        user_id=current_user.id,
        source=source,
        search=search,
        page=page,
        page_size=page_size,
    )
    return PaginatedCustomersResponse(
        items=[CustomerResponse.model_validate(c) for c in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/{customer_id}", response_model=CustomerResponse)
def get_customer(
    customer_id: uuid.UUID,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> CustomerResponse:
    customer = repository.get_customer_for_user(
        db,
        company_id=current_user.company_id,
        customer_id=customer_id,
        is_admin=current_user.role.name == "ADMIN",
        user_id=current_user.id,
    )
    if customer is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Customer not found."
        )
    return CustomerResponse.model_validate(customer)


@router.patch("/{customer_id}", response_model=CustomerResponse)
def update_customer(
    customer_id: uuid.UUID,
    payload: CustomerUpdateRequest,
    request: Request,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> CustomerResponse:
    customer = service.update_customer(
        db,
        admin_user=admin_user,
        customer_id=customer_id,
        payload=payload,
        ip_address=get_client_ip(request),
        user_agent=get_user_agent(request),
    )
    return CustomerResponse.model_validate(customer)
