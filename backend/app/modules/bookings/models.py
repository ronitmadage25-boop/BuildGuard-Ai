"""SQLAlchemy models for Bookings, Price Integrity Snapshots, and Double-Booking Prevention."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Booking(Base):
    """Property booking request with immutable price snapshot and reservation locking."""

    __tablename__ = "bookings"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("companies.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    booking_reference: Mapped[str] = mapped_column(String(64), nullable=False)
    customer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("customers.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    lead_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("leads.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    property_unit_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("property_units.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    salesperson_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    approved_base_price_snapshot: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False
    )
    approved_additional_charges_snapshot: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False
    )
    approved_taxes_snapshot: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False
    )
    approved_total_price_snapshot: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False
    )
    pricing_version_snapshot: Mapped[int] = mapped_column(Integer, nullable=False)

    proposed_price: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    has_price_exception: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    price_variance_amount: Mapped[Decimal] = mapped_column(
        Numeric(14, 2),
        nullable=False,
        default=Decimal("0.00"),
        server_default=text("0.00"),
    )
    price_exception_authorized: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    booking_amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)

    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="PENDING_APPROVAL",
        server_default="PENDING_APPROVAL",
    )
    reservation_expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )
    requested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=text("now()")
    )
    reviewed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    review_remarks: Mapped[str | None] = mapped_column(String(500), nullable=True)
    cancelled_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    cancelled_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=text("now()")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        onupdate=utc_now,
        server_default=text("now()"),
    )

    __table_args__ = (
        UniqueConstraint(
            "company_id", "booking_reference", name="uq_bookings_company_reference"
        ),
        CheckConstraint(
            "status IN ('PENDING_APPROVAL', 'APPROVED', 'REJECTED', 'CANCELLED', 'EXPIRED')",
            name="bookings_status_valid",
        ),
        CheckConstraint("proposed_price > 0", name="bookings_proposed_price_pos"),
        CheckConstraint(
            "booking_amount IS NULL OR booking_amount >= 0",
            name="bookings_amount_non_neg",
        ),
        # Partial unique index enforces at database level that at most one active
        # reservation or approved booking may claim any single property unit.
        Index(
            "uq_bookings_active_unit_lock",
            "property_unit_id",
            unique=True,
            postgresql_where=text("status IN ('PENDING_APPROVAL', 'APPROVED')"),
        ),
        Index(
            "ix_bookings_company_status_time",
            "company_id",
            "status",
            "requested_at",
        ),
    )
