"""Booking lifecycle, row-locked concurrency control, price snapshots, and expiry service."""

from __future__ import annotations

import secrets
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.modules.audit.service import record_audit_log
from app.modules.bookings.models import Booking
from app.modules.bookings.schemas import (
    BookingApproveRequest,
    BookingCancelRequest,
    BookingCreateRequest,
    BookingRejectRequest,
)
from app.modules.crm.models import Lead, LeadActivity
from app.modules.crm.repository import get_customer_for_user, get_lead_for_user
from app.modules.identity.models import User
from app.modules.inventory.models import Project, PropertyUnit
from app.modules.inventory.repository import get_unit_in_company


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _generate_booking_reference() -> str:
    stamp = utc_now().strftime("%Y%m%d")
    suffix = secrets.token_hex(3).upper()
    return f"BG-{stamp}-{suffix}"


def expire_stale_reservations(
    db: Session,
    *,
    company_id: uuid.UUID,
    property_unit_id: uuid.UUID | None = None,
    actor_user_id: uuid.UUID | None = None,
    actor_role: str | None = None,
) -> list[uuid.UUID]:
    """Expire overdue PENDING_APPROVAL reservations and release RESERVED property units."""
    now = utc_now()
    stmt = (
        select(Booking)
        .where(
            Booking.company_id == company_id,
            Booking.status == "PENDING_APPROVAL",
            Booking.reservation_expires_at <= now,
        )
        .with_for_update(skip_locked=True)
    )
    if property_unit_id is not None:
        stmt = stmt.where(Booking.property_unit_id == property_unit_id)

    stale_bookings = list(db.scalars(stmt).all())
    expired_ids: list[uuid.UUID] = []

    for booking in stale_bookings:
        unit = get_unit_in_company(
            db,
            company_id=company_id,
            unit_id=booking.property_unit_id,
            for_update=True,
        )
        booking.status = "EXPIRED"
        expired_ids.append(booking.id)

        if unit is not None and unit.availability_status == "RESERVED":
            unit.availability_status = "AVAILABLE"
            record_audit_log(
                db,
                company_id=company_id,
                actor_user_id=actor_user_id,
                actor_role=actor_role,
                action="PROPERTY_STATUS_CHANGED",
                resource_type="property_unit",
                resource_id=str(unit.id),
                details={
                    "previous_status": "RESERVED",
                    "new_status": "AVAILABLE",
                    "reason": "reservation_expired",
                },
            )

        record_audit_log(
            db,
            company_id=company_id,
            actor_user_id=actor_user_id,
            actor_role=actor_role,
            action="BOOKING_RESERVATION_EXPIRED",
            resource_type="booking",
            resource_id=str(booking.id),
            details={"property_unit_id": str(booking.property_unit_id)},
        )

    if expired_ids:
        db.flush()
    return expired_ids


def create_booking_request(
    db: Session,
    *,
    current_user: User,
    payload: BookingCreateRequest,
    settings: Settings,
    ip_address: str,
    user_agent: str | None,
) -> Booking:
    is_admin = current_user.role.name == "ADMIN"

    customer = get_customer_for_user(
        db,
        company_id=current_user.company_id,
        customer_id=payload.customer_id,
        is_admin=is_admin,
        user_id=current_user.id,
    )
    if customer is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Customer not found or not assigned to you.",
        )

    lead: Lead | None = None
    if payload.lead_id is not None:
        lead = get_lead_for_user(
            db,
            company_id=current_user.company_id,
            lead_id=payload.lead_id,
            is_admin=is_admin,
            user_id=current_user.id,
        )
        if lead is None or lead.customer_id != customer.id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Lead not found for this customer.",
            )

    # First release any expired pending reservations on the target unit.
    expire_stale_reservations(
        db,
        company_id=current_user.company_id,
        property_unit_id=payload.property_unit_id,
        actor_user_id=current_user.id,
        actor_role=current_user.role.name,
    )

    # Acquire row-level lock on property_units to prevent concurrent reservation races.
    unit = get_unit_in_company(
        db,
        company_id=current_user.company_id,
        unit_id=payload.property_unit_id,
        for_update=True,
    )
    if unit is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Property unit not found."
        )

    if not is_admin:
        project = db.scalar(
            select(Project).where(
                Project.id == unit.project_id,
                Project.company_id == current_user.company_id,
            )
        )
        if (
            not unit.is_published
            or project is None
            or not project.is_published
            or project.is_archived
        ):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Property unit is not published for booking.",
            )

    if unit.availability_status != "AVAILABLE":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Property unit is not available (current status: {unit.availability_status}).",
        )

    approved_total = unit.approved_total_price
    proposed_price = (
        payload.proposed_price
        if payload.proposed_price is not None
        else approved_total
    )
    variance = (proposed_price - approved_total).quantize(Decimal("0.01"))
    has_exception = variance != Decimal("0.00")

    ttl_hours = payload.reservation_ttl_hours or settings.booking_reservation_ttl_hours
    now = utc_now()
    expires_at = now + timedelta(hours=ttl_hours)

    booking = Booking(
        company_id=current_user.company_id,
        booking_reference=_generate_booking_reference(),
        customer_id=customer.id,
        lead_id=lead.id if lead is not None else None,
        property_unit_id=unit.id,
        salesperson_id=current_user.id,
        approved_base_price_snapshot=unit.approved_base_price,
        approved_additional_charges_snapshot=unit.additional_charges,
        approved_taxes_snapshot=unit.applicable_taxes,
        approved_total_price_snapshot=approved_total,
        pricing_version_snapshot=unit.pricing_version,
        proposed_price=proposed_price,
        has_price_exception=has_exception,
        price_variance_amount=variance,
        price_exception_authorized=False,
        booking_amount=payload.booking_amount,
        status="PENDING_APPROVAL",
        reservation_expires_at=expires_at,
        requested_at=now,
    )
    unit.availability_status = "RESERVED"
    db.add(booking)

    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Property unit already has an active reservation or booking.",
        ) from exc

    if lead is not None:
        prev_lead_status = lead.status
        lead.status = "BOOKING_REQUESTED"
        db.add(
            LeadActivity(
                company_id=current_user.company_id,
                lead_id=lead.id,
                actor_user_id=current_user.id,
                activity_type="BOOKING_SUBMITTED",
                previous_status=prev_lead_status,
                new_status="BOOKING_REQUESTED",
                note=f"Booking request {booking.booking_reference} submitted",
            )
        )

    if has_exception:
        record_audit_log(
            db,
            company_id=current_user.company_id,
            actor_user_id=current_user.id,
            actor_role=current_user.role.name,
            action="BOOKING_PRICE_EXCEPTION_RECORDED",
            resource_type="booking",
            resource_id=str(booking.id),
            ip_address=ip_address,
            user_agent=user_agent,
            details={
                "approved_total_price": str(approved_total),
                "proposed_price": str(proposed_price),
                "variance_amount": str(variance),
            },
        )

    record_audit_log(
        db,
        company_id=current_user.company_id,
        actor_user_id=current_user.id,
        actor_role=current_user.role.name,
        action="BOOKING_REQUESTED",
        resource_type="booking",
        resource_id=str(booking.id),
        ip_address=ip_address,
        user_agent=user_agent,
        details={
            "booking_reference": booking.booking_reference,
            "property_unit_id": str(unit.id),
            "pricing_version_snapshot": unit.pricing_version,
            "has_price_exception": has_exception,
        },
    )
    record_audit_log(
        db,
        company_id=current_user.company_id,
        actor_user_id=current_user.id,
        actor_role=current_user.role.name,
        action="PROPERTY_STATUS_CHANGED",
        resource_type="property_unit",
        resource_id=str(unit.id),
        ip_address=ip_address,
        user_agent=user_agent,
        details={"previous_status": "AVAILABLE", "new_status": "RESERVED"},
    )

    db.commit()
    db.refresh(booking)
    return booking


def _get_locked_booking_and_unit(
    db: Session, *, company_id: uuid.UUID, booking_id: uuid.UUID
) -> tuple[Booking, PropertyUnit]:
    booking = db.scalar(
        select(Booking)
        .where(
            Booking.id == booking_id,
            Booking.company_id == company_id,
        )
        .with_for_update()
    )
    if booking is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Booking not found."
        )
    unit = get_unit_in_company(
        db,
        company_id=company_id,
        unit_id=booking.property_unit_id,
        for_update=True,
    )
    if unit is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Property unit not found."
        )
    return booking, unit


def approve_booking(
    db: Session,
    *,
    admin_user: User,
    booking_id: uuid.UUID,
    payload: BookingApproveRequest,
    ip_address: str,
    user_agent: str | None,
) -> Booking:
    booking, unit = _get_locked_booking_and_unit(
        db, company_id=admin_user.company_id, booking_id=booking_id
    )
    if booking.status != "PENDING_APPROVAL":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Only PENDING_APPROVAL bookings can be approved (current: {booking.status}).",
        )

    now = utc_now()
    if booking.reservation_expires_at <= now:
        booking.status = "EXPIRED"
        if unit.availability_status == "RESERVED":
            unit.availability_status = "AVAILABLE"
        record_audit_log(
            db,
            company_id=admin_user.company_id,
            actor_user_id=admin_user.id,
            actor_role=admin_user.role.name,
            action="BOOKING_RESERVATION_EXPIRED",
            resource_type="booking",
            resource_id=str(booking.id),
            ip_address=ip_address,
            user_agent=user_agent,
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Booking reservation has expired and the unit has been released.",
        )

    if booking.has_price_exception and not payload.authorize_price_exception:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "Booking proposed price differs from approved price. Explicit "
                "administrator authorization (authorize_price_exception=true) is required."
            ),
        )

    booking.status = "APPROVED"
    booking.price_exception_authorized = booking.has_price_exception
    booking.reviewed_by_user_id = admin_user.id
    booking.reviewed_at = now
    booking.review_remarks = (
        payload.review_remarks.strip() if payload.review_remarks else None
    )

    prev_unit_status = unit.availability_status
    unit.availability_status = "BOOKED"

    if booking.lead_id is not None:
        lead = db.scalar(
            select(Lead).where(
                Lead.id == booking.lead_id, Lead.company_id == admin_user.company_id
            )
        )
        if lead is not None:
            prev_lead_status = lead.status
            lead.status = "CONVERTED"
            db.add(
                LeadActivity(
                    company_id=admin_user.company_id,
                    lead_id=lead.id,
                    actor_user_id=admin_user.id,
                    activity_type="STATUS_CHANGED",
                    previous_status=prev_lead_status,
                    new_status="CONVERTED",
                    note=f"Booking {booking.booking_reference} approved",
                )
            )

    from app.modules.transcription.price_verification_service import (
        mark_price_verifications_stale_for_unit,
    )

    mark_price_verifications_stale_for_unit(
        db,
        unit_id=unit.id,
        company_id=admin_user.company_id,
        reason=f"Booking {booking.booking_reference} approved; re-verify authorized discounts or price variances.",
    )

    record_audit_log(
        db,
        company_id=admin_user.company_id,
        actor_user_id=admin_user.id,
        actor_role=admin_user.role.name,
        action="BOOKING_APPROVED",
        resource_type="booking",
        resource_id=str(booking.id),
        ip_address=ip_address,
        user_agent=user_agent,
        details={
            "price_exception_authorized": booking.price_exception_authorized,
            "approved_total_price_snapshot": str(
                booking.approved_total_price_snapshot
            ),
            "proposed_price": str(booking.proposed_price),
        },
    )
    record_audit_log(
        db,
        company_id=admin_user.company_id,
        actor_user_id=admin_user.id,
        actor_role=admin_user.role.name,
        action="PROPERTY_STATUS_CHANGED",
        resource_type="property_unit",
        resource_id=str(unit.id),
        ip_address=ip_address,
        user_agent=user_agent,
        details={"previous_status": prev_unit_status, "new_status": "BOOKED"},
    )
    db.commit()
    db.refresh(booking)
    return booking


def reject_booking(
    db: Session,
    *,
    admin_user: User,
    booking_id: uuid.UUID,
    payload: BookingRejectRequest,
    ip_address: str,
    user_agent: str | None,
) -> Booking:
    booking, unit = _get_locked_booking_and_unit(
        db, company_id=admin_user.company_id, booking_id=booking_id
    )
    if booking.status != "PENDING_APPROVAL":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Only PENDING_APPROVAL bookings can be rejected (current: {booking.status}).",
        )

    booking.status = "REJECTED"
    booking.reviewed_by_user_id = admin_user.id
    booking.reviewed_at = utc_now()
    booking.review_remarks = payload.review_remarks.strip()

    prev_unit_status = unit.availability_status
    if unit.availability_status == "RESERVED":
        unit.availability_status = "AVAILABLE"

    record_audit_log(
        db,
        company_id=admin_user.company_id,
        actor_user_id=admin_user.id,
        actor_role=admin_user.role.name,
        action="BOOKING_REJECTED",
        resource_type="booking",
        resource_id=str(booking.id),
        ip_address=ip_address,
        user_agent=user_agent,
        details={"remarks": booking.review_remarks},
    )
    if unit.availability_status != prev_unit_status:
        record_audit_log(
            db,
            company_id=admin_user.company_id,
            actor_user_id=admin_user.id,
            actor_role=admin_user.role.name,
            action="PROPERTY_STATUS_CHANGED",
            resource_type="property_unit",
            resource_id=str(unit.id),
            ip_address=ip_address,
            user_agent=user_agent,
            details={"previous_status": prev_unit_status, "new_status": "AVAILABLE"},
        )
    db.commit()
    db.refresh(booking)
    return booking


def cancel_booking(
    db: Session,
    *,
    current_user: User,
    booking_id: uuid.UUID,
    payload: BookingCancelRequest,
    ip_address: str,
    user_agent: str | None,
) -> Booking:
    is_admin = current_user.role.name == "ADMIN"
    booking, unit = _get_locked_booking_and_unit(
        db, company_id=current_user.company_id, booking_id=booking_id
    )

    if not is_admin:
        if booking.salesperson_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Booking not found."
            )
        if booking.status != "PENDING_APPROVAL":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Salespersons can only cancel their own PENDING_APPROVAL bookings.",
            )

    if booking.status in ("REJECTED", "CANCELLED", "EXPIRED"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Booking is already {booking.status}.",
        )
    if unit.availability_status == "SOLD":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot cancel a booking for an already SOLD property.",
        )

    booking.status = "CANCELLED"
    booking.cancelled_by_user_id = current_user.id
    booking.cancelled_at = utc_now()
    if payload.reason:
        booking.review_remarks = payload.reason.strip()

    prev_unit_status = unit.availability_status
    if unit.availability_status in ("RESERVED", "BOOKED"):
        unit.availability_status = "AVAILABLE"

    record_audit_log(
        db,
        company_id=current_user.company_id,
        actor_user_id=current_user.id,
        actor_role=current_user.role.name,
        action="BOOKING_CANCELLED",
        resource_type="booking",
        resource_id=str(booking.id),
        ip_address=ip_address,
        user_agent=user_agent,
        details={"reason": booking.review_remarks},
    )
    if unit.availability_status != prev_unit_status:
        record_audit_log(
            db,
            company_id=current_user.company_id,
            actor_user_id=current_user.id,
            actor_role=current_user.role.name,
            action="PROPERTY_STATUS_CHANGED",
            resource_type="property_unit",
            resource_id=str(unit.id),
            ip_address=ip_address,
            user_agent=user_agent,
            details={"previous_status": prev_unit_status, "new_status": "AVAILABLE"},
        )
    db.commit()
    db.refresh(booking)
    return booking


def list_bookings(
    db: Session,
    *,
    current_user: User,
    status_filter: str | None = None,
    property_unit_id: uuid.UUID | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[Booking], int]:
    stmt = select(Booking).where(Booking.company_id == current_user.company_id)
    if current_user.role.name != "ADMIN":
        stmt = stmt.where(Booking.salesperson_id == current_user.id)
    if status_filter:
        stmt = stmt.where(Booking.status == status_filter)
    if property_unit_id:
        stmt = stmt.where(Booking.property_unit_id == property_unit_id)

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    items = (
        db.scalars(
            stmt.order_by(Booking.requested_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .all()
    )
    return list(items), int(total)


def get_booking_detail(
    db: Session, *, current_user: User, booking_id: uuid.UUID
) -> Booking:
    stmt = select(Booking).where(
        Booking.id == booking_id, Booking.company_id == current_user.company_id
    )
    if current_user.role.name != "ADMIN":
        stmt = stmt.where(Booking.salesperson_id == current_user.id)
    booking = db.scalar(stmt)
    if booking is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Booking not found."
        )
    return booking
