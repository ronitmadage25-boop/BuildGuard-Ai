"""Property unit inventory, immutable pricing history, and SOLD transition endpoints."""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.modules.identity.dependencies import (
    get_client_ip,
    get_current_active_user,
    get_user_agent,
    require_admin,
)
from app.modules.identity.models import User
from app.modules.inventory import repository, service
from app.modules.inventory.schemas import (
    AvailabilityStatus,
    ConstructionStatus,
    PaginatedPropertiesResponse,
    PropertyPriceHistoryResponse,
    PropertyPriceUpdateRequest,
    PropertyUnitCreateRequest,
    PropertyUnitResponse,
    PropertyUnitUpdateRequest,
)

router = APIRouter(prefix="/properties", tags=["properties"])


@router.post("", response_model=PropertyUnitResponse, status_code=status.HTTP_201_CREATED)
def create_property(
    payload: PropertyUnitCreateRequest,
    request: Request,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> PropertyUnitResponse:
    unit = service.create_property_unit(
        db,
        admin_user=admin_user,
        payload=payload,
        ip_address=get_client_ip(request),
        user_agent=get_user_agent(request),
    )
    return PropertyUnitResponse.model_validate(unit)


@router.get("", response_model=PaginatedPropertiesResponse)
def list_properties(
    project_id: uuid.UUID | None = Query(default=None),
    wing_id: uuid.UUID | None = Query(default=None),
    floor_id: uuid.UUID | None = Query(default=None),
    property_type: str | None = Query(default=None),
    availability_status: AvailabilityStatus | None = Query(default=None),
    construction_status: ConstructionStatus | None = Query(default=None),
    min_price: Decimal | None = Query(default=None, ge=Decimal("0")),
    max_price: Decimal | None = Query(default=None, ge=Decimal("0")),
    search: str | None = Query(default=None),
    sort_by: Literal["newest", "price_asc", "price_desc", "unit_asc"] = Query(
        default="newest"
    ),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> PaginatedPropertiesResponse:
    items, total = repository.list_properties(
        db,
        company_id=current_user.company_id,
        is_admin=current_user.role.name == "ADMIN",
        project_id=project_id,
        wing_id=wing_id,
        floor_id=floor_id,
        property_type=property_type,
        availability_status=availability_status,
        construction_status=construction_status,
        min_price=min_price,
        max_price=max_price,
        search=search,
        sort_by=sort_by,
        page=page,
        page_size=page_size,
    )
    return PaginatedPropertiesResponse(
        items=[PropertyUnitResponse.model_validate(item) for item in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/{unit_id}", response_model=PropertyUnitResponse)
def get_property(
    unit_id: uuid.UUID,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> PropertyUnitResponse:
    unit = service.get_property_detail(
        db, current_user=current_user, unit_id=unit_id
    )
    return PropertyUnitResponse.model_validate(unit)


@router.patch("/{unit_id}", response_model=PropertyUnitResponse)
def update_property(
    unit_id: uuid.UUID,
    payload: PropertyUnitUpdateRequest,
    request: Request,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> PropertyUnitResponse:
    unit = service.update_property_metadata(
        db,
        admin_user=admin_user,
        unit_id=unit_id,
        payload=payload,
        ip_address=get_client_ip(request),
        user_agent=get_user_agent(request),
    )
    return PropertyUnitResponse.model_validate(unit)


@router.patch("/{unit_id}/price", response_model=PropertyUnitResponse)
def update_property_price(
    unit_id: uuid.UUID,
    payload: PropertyPriceUpdateRequest,
    request: Request,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> PropertyUnitResponse:
    unit = service.update_property_price(
        db,
        admin_user=admin_user,
        unit_id=unit_id,
        payload=payload,
        ip_address=get_client_ip(request),
        user_agent=get_user_agent(request),
    )
    return PropertyUnitResponse.model_validate(unit)


@router.get("/{unit_id}/price-history", response_model=list[PropertyPriceHistoryResponse])
def get_price_history(
    unit_id: uuid.UUID,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> list[PropertyPriceHistoryResponse]:
    unit = service.get_property_detail(
        db, current_user=current_user, unit_id=unit_id
    )
    rows = repository.list_price_history(
        db, company_id=current_user.company_id, unit_id=unit.id
    )
    return [PropertyPriceHistoryResponse.model_validate(r) for r in rows]


@router.patch("/{unit_id}/mark-sold", response_model=PropertyUnitResponse)
def mark_property_sold(
    unit_id: uuid.UUID,
    request: Request,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> PropertyUnitResponse:
    unit = service.mark_property_sold(
        db,
        admin_user=admin_user,
        unit_id=unit_id,
        ip_address=get_client_ip(request),
        user_agent=get_user_agent(request),
    )
    return PropertyUnitResponse.model_validate(unit)
