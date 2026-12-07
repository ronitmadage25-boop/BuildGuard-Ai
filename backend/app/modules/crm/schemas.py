"""Pydantic v2 DTOs for customers, leads, and immutable lead activities."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

LeadPriority = Literal["LOW", "MEDIUM", "HIGH"]
LeadStatus = Literal[
    "NEW",
    "CONTACTED",
    "SITE_VISIT",
    "NEGOTIATION",
    "BOOKING_REQUESTED",
    "CONVERTED",
    "LOST",
]
SalespersonAllowedLeadStatus = Literal[
    "NEW",
    "CONTACTED",
    "SITE_VISIT",
    "NEGOTIATION",
    "LOST",
]
PreferredChannel = Literal["PHONE", "WHATSAPP", "EMAIL", "SMS"]
PurchasePurpose = Literal["SELF_USE", "INVESTMENT"]


class CustomerCreateRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=200)
    primary_phone: str = Field(min_length=7, max_length=32)
    alternate_phone: str | None = Field(default=None, max_length=32)
    email: EmailStr | None = None
    address: str | None = Field(default=None, max_length=500)
    budget_min: Decimal | None = Field(default=None, ge=Decimal("0"))
    budget_max: Decimal | None = Field(default=None, ge=Decimal("0"))
    preferred_location: str | None = Field(default=None, max_length=200)
    preferred_property_type: str | None = Field(default=None, max_length=64)
    purchase_purpose: PurchasePurpose | None = None
    expected_purchase_timeline: str | None = Field(default=None, max_length=64)
    requirements: str | None = Field(default=None, max_length=4000)
    source: str = Field(default="WALK_IN", min_length=2, max_length=64)
    notes: str | None = Field(default=None, max_length=4000)
    contact_consent: bool = True
    preferred_channel: PreferredChannel = "PHONE"
    # Optional lead orchestration (auto-enabled for salesperson self-created customers)
    create_lead: bool | None = None
    interested_project_id: uuid.UUID | None = None
    interested_unit_id: uuid.UUID | None = None
    priority: LeadPriority = "MEDIUM"
    next_follow_up_at: datetime | None = None
    lead_notes: str | None = Field(default=None, max_length=4000)
    assigned_to_user_id: uuid.UUID | None = None

    @field_validator("budget_min", "budget_max", mode="after")
    @classmethod
    def quantize_budget(cls, val: Decimal | None) -> Decimal | None:
        return val.quantize(Decimal("0.01")) if val is not None else None

    @model_validator(mode="after")
    def check_budget_range(self) -> "CustomerCreateRequest":
        if (
            self.budget_min is not None
            and self.budget_max is not None
            and self.budget_max < self.budget_min
        ):
            raise ValueError("budget_max must be greater than or equal to budget_min.")
        return self


class CustomerUpdateRequest(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=200)
    alternate_phone: str | None = Field(default=None, max_length=32)
    email: EmailStr | None = None
    address: str | None = Field(default=None, max_length=500)
    budget_min: Decimal | None = Field(default=None, ge=Decimal("0"))
    budget_max: Decimal | None = Field(default=None, ge=Decimal("0"))
    preferred_location: str | None = Field(default=None, max_length=200)
    preferred_property_type: str | None = Field(default=None, max_length=64)
    purchase_purpose: PurchasePurpose | None = None
    expected_purchase_timeline: str | None = Field(default=None, max_length=64)
    requirements: str | None = Field(default=None, max_length=4000)
    source: str | None = Field(default=None, min_length=2, max_length=64)
    notes: str | None = Field(default=None, max_length=4000)
    contact_consent: bool | None = None
    preferred_channel: PreferredChannel | None = None

    @field_validator("budget_min", "budget_max", mode="after")
    @classmethod
    def quantize_budget(cls, val: Decimal | None) -> Decimal | None:
        return val.quantize(Decimal("0.01")) if val is not None else None


class CustomerAssignRequest(BaseModel):
    assigned_to_user_id: uuid.UUID
    reassign_open_leads: bool = True
    note: str | None = Field(default=None, max_length=1000)


class CustomerResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    company_id: uuid.UUID
    full_name: str
    primary_phone: str
    alternate_phone: str | None
    email: str | None
    address: str | None
    budget_min: Decimal | None
    budget_max: Decimal | None
    preferred_location: str | None
    preferred_property_type: str | None
    purchase_purpose: str | None = None
    expected_purchase_timeline: str | None = None
    requirements: str | None
    source: str
    notes: str | None
    contact_consent: bool
    preferred_channel: str
    created_by_user_id: uuid.UUID | None = None
    created_by_name: str | None = None
    assigned_to_user_id: uuid.UUID | None = None
    assigned_to_name: str | None = None
    assigned_by_user_id: uuid.UUID | None = None
    assigned_at: datetime | None = None
    initial_lead_id: uuid.UUID | None = None
    created_at: datetime
    updated_at: datetime


class PaginatedCustomersResponse(BaseModel):
    items: list[CustomerResponse]
    total: int
    page: int
    page_size: int


class LeadCreateRequest(BaseModel):
    customer_id: uuid.UUID
    interested_project_id: uuid.UUID | None = None
    interested_unit_id: uuid.UUID | None = None
    assigned_to_user_id: uuid.UUID | None = None
    priority: LeadPriority = "MEDIUM"
    next_follow_up_at: datetime | None = None
    notes: str | None = Field(default=None, max_length=4000)


class LeadAssignRequest(BaseModel):
    assigned_to_user_id: uuid.UUID
    note: str | None = Field(default=None, max_length=1000)


class LeadUpdateRequest(BaseModel):
    status: LeadStatus | None = None
    priority: LeadPriority | None = None
    next_follow_up_at: datetime | None = None
    notes: str | None = Field(default=None, max_length=4000)


class LeadActivityCreateRequest(BaseModel):
    activity_type: Literal["NOTE_ADDED", "FOLLOW_UP_SCHEDULED", "FOLLOW_UP_COMPLETED"] = "NOTE_ADDED"
    note: str = Field(min_length=1, max_length=4000)
    follow_up_at: datetime | None = None


class LeadActivityResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    company_id: uuid.UUID
    lead_id: uuid.UUID
    actor_user_id: uuid.UUID | None
    activity_type: str
    previous_status: str | None
    new_status: str | None
    note: str | None
    follow_up_at: datetime | None
    created_at: datetime


class LeadResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    company_id: uuid.UUID
    customer_id: uuid.UUID
    interested_project_id: uuid.UUID | None
    interested_unit_id: uuid.UUID | None
    assigned_to_user_id: uuid.UUID | None
    assigned_by_user_id: uuid.UUID | None
    assigned_at: datetime | None
    priority: str
    status: str
    next_follow_up_at: datetime | None
    notes: str | None
    created_at: datetime
    updated_at: datetime


class LeadDetailResponse(LeadResponse):
    customer: CustomerResponse
    activities: list[LeadActivityResponse]


class PaginatedLeadsResponse(BaseModel):
    items: list[LeadResponse]
    total: int
    page: int
    page_size: int
