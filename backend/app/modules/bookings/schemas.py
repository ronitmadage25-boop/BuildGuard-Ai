"""Pydantic v2 DTOs for booking requests, price exceptions, approvals, and expiries."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

BookingStatus = Literal[
    "PENDING_APPROVAL", "APPROVED", "REJECTED", "CANCELLED", "EXPIRED"
]


class BookingCreateRequest(BaseModel):
    customer_id: uuid.UUID
    property_unit_id: uuid.UUID
    lead_id: uuid.UUID | None = None
    proposed_price: Decimal | None = Field(default=None, gt=Decimal("0"))
    booking_amount: Decimal | None = Field(default=None, ge=Decimal("0"))
    reservation_ttl_hours: int | None = Field(default=None, ge=1, le=168)

    @field_validator("proposed_price", "booking_amount", mode="after")
    @classmethod
    def quantize_money(cls, val: Decimal | None) -> Decimal | None:
        return val.quantize(Decimal("0.01")) if val is not None else None


class BookingApproveRequest(BaseModel):
    authorize_price_exception: bool = False
    review_remarks: str | None = Field(default=None, max_length=500)


class BookingRejectRequest(BaseModel):
    review_remarks: str = Field(min_length=3, max_length=500)


class BookingCancelRequest(BaseModel):
    reason: str | None = Field(default=None, max_length=500)


class BookingResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    company_id: uuid.UUID
    booking_reference: str
    customer_id: uuid.UUID
    lead_id: uuid.UUID | None
    property_unit_id: uuid.UUID
    salesperson_id: uuid.UUID
    approved_base_price_snapshot: Decimal
    approved_additional_charges_snapshot: Decimal
    approved_taxes_snapshot: Decimal
    approved_total_price_snapshot: Decimal
    pricing_version_snapshot: int
    proposed_price: Decimal
    has_price_exception: bool
    price_variance_amount: Decimal
    price_exception_authorized: bool
    booking_amount: Decimal | None
    status: str
    reservation_expires_at: datetime
    requested_at: datetime
    reviewed_by_user_id: uuid.UUID | None
    reviewed_at: datetime | None
    review_remarks: str | None
    cancelled_by_user_id: uuid.UUID | None
    cancelled_at: datetime | None
    created_at: datetime
    updated_at: datetime


class PaginatedBookingsResponse(BaseModel):
    items: list[BookingResponse]
    total: int
    page: int
    page_size: int


class ExpireReservationsResponse(BaseModel):
    expired_count: int
    expired_booking_ids: list[uuid.UUID]
