"""Booking requests, price-exception approvals, cancellation, and expiry endpoints."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.modules.bookings import service
from app.modules.bookings.schemas import (
    BookingApproveRequest,
    BookingCancelRequest,
    BookingCreateRequest,
    BookingRejectRequest,
    BookingResponse,
    BookingStatus,
    ExpireReservationsResponse,
    PaginatedBookingsResponse,
)
from app.modules.identity.dependencies import (
    get_client_ip,
    get_current_active_user,
    get_user_agent,
    require_admin,
)
from app.modules.identity.models import User

router = APIRouter(prefix="/bookings", tags=["bookings"])


@router.post("", response_model=BookingResponse, status_code=status.HTTP_201_CREATED)
def create_booking(
    payload: BookingCreateRequest,
    request: Request,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> BookingResponse:
    booking = service.create_booking_request(
        db,
        current_user=current_user,
        payload=payload,
        settings=settings,
        ip_address=get_client_ip(request),
        user_agent=get_user_agent(request),
    )
    return BookingResponse.model_validate(booking)


@router.get("", response_model=PaginatedBookingsResponse)
def list_bookings(
    status_filter: BookingStatus | None = Query(default=None, alias="status"),
    property_unit_id: uuid.UUID | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> PaginatedBookingsResponse:
    items, total = service.list_bookings(
        db,
        current_user=current_user,
        status_filter=status_filter,
        property_unit_id=property_unit_id,
        page=page,
        page_size=page_size,
    )
    return PaginatedBookingsResponse(
        items=[BookingResponse.model_validate(b) for b in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post("/expire-stale", response_model=ExpireReservationsResponse)
def expire_stale_reservations(
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> ExpireReservationsResponse:
    expired_ids = service.expire_stale_reservations(
        db,
        company_id=admin_user.company_id,
        actor_user_id=admin_user.id,
        actor_role=admin_user.role.name,
    )
    db.commit()
    return ExpireReservationsResponse(
        expired_count=len(expired_ids),
        expired_booking_ids=expired_ids,
    )


@router.get("/{booking_id}", response_model=BookingResponse)
def get_booking(
    booking_id: uuid.UUID,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> BookingResponse:
    booking = service.get_booking_detail(
        db, current_user=current_user, booking_id=booking_id
    )
    return BookingResponse.model_validate(booking)


@router.post("/{booking_id}/approve", response_model=BookingResponse)
def approve_booking(
    booking_id: uuid.UUID,
    payload: BookingApproveRequest,
    request: Request,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> BookingResponse:
    booking = service.approve_booking(
        db,
        admin_user=admin_user,
        booking_id=booking_id,
        payload=payload,
        ip_address=get_client_ip(request),
        user_agent=get_user_agent(request),
    )
    return BookingResponse.model_validate(booking)


@router.post("/{booking_id}/reject", response_model=BookingResponse)
def reject_booking(
    booking_id: uuid.UUID,
    payload: BookingRejectRequest,
    request: Request,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> BookingResponse:
    booking = service.reject_booking(
        db,
        admin_user=admin_user,
        booking_id=booking_id,
        payload=payload,
        ip_address=get_client_ip(request),
        user_agent=get_user_agent(request),
    )
    return BookingResponse.model_validate(booking)


@router.post("/{booking_id}/cancel", response_model=BookingResponse)
def cancel_booking(
    booking_id: uuid.UUID,
    payload: BookingCancelRequest,
    request: Request,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> BookingResponse:
    booking = service.cancel_booking(
        db,
        current_user=current_user,
        booking_id=booking_id,
        payload=payload,
        ip_address=get_client_ip(request),
        user_agent=get_user_agent(request),
    )
    return BookingResponse.model_validate(booking)
