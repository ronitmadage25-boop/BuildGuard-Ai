"""Pydantic v2 DTOs for projects, wings, floors, property units, and price history."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

ProjectStatus = Literal["PLANNED", "UNDER_CONSTRUCTION", "COMPLETED", "ON_HOLD"]
AvailabilityStatus = Literal["AVAILABLE", "ON_HOLD", "RESERVED", "BOOKED", "SOLD"]
ConstructionStatus = Literal[
    "PLANNED", "IN_PROGRESS", "FINISHING", "READY_FOR_POSSESSION"
]


def _quantize_money(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"))


class ProjectCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    code: str = Field(min_length=2, max_length=64)
    description: str | None = Field(default=None, max_length=4000)
    address: str = Field(min_length=4, max_length=500)
    city: str = Field(min_length=2, max_length=120)
    state: str = Field(min_length=2, max_length=120)
    pin_code: str = Field(min_length=4, max_length=16)
    rera_number: str | None = Field(default=None, max_length=120)
    project_type: str = Field(default="RESIDENTIAL", min_length=2, max_length=64)
    start_date: date | None = None
    expected_completion_date: date | None = None
    status: ProjectStatus = "PLANNED"
    construction_progress_percent: Decimal = Field(
        default=Decimal("0.00"), ge=Decimal("0"), le=Decimal("100")
    )
    is_published: bool = False

    @model_validator(mode="after")
    def validate_dates(self) -> "ProjectCreateRequest":
        if (
            self.start_date
            and self.expected_completion_date
            and self.expected_completion_date < self.start_date
        ):
            raise ValueError(
                "expected_completion_date cannot be earlier than start_date."
            )
        return self


class ProjectUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    description: str | None = Field(default=None, max_length=4000)
    address: str | None = Field(default=None, min_length=4, max_length=500)
    city: str | None = Field(default=None, min_length=2, max_length=120)
    state: str | None = Field(default=None, min_length=2, max_length=120)
    pin_code: str | None = Field(default=None, min_length=4, max_length=16)
    rera_number: str | None = Field(default=None, max_length=120)
    project_type: str | None = Field(default=None, min_length=2, max_length=64)
    start_date: date | None = None
    expected_completion_date: date | None = None
    status: ProjectStatus | None = None
    construction_progress_percent: Decimal | None = Field(
        default=None, ge=Decimal("0"), le=Decimal("100")
    )
    is_published: bool | None = None


class ProjectResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    company_id: uuid.UUID
    name: str
    code: str
    description: str | None
    address: str
    city: str
    state: str
    pin_code: str
    rera_number: str | None
    project_type: str
    start_date: date | None
    expected_completion_date: date | None
    status: str
    construction_progress_percent: Decimal
    is_published: bool
    is_archived: bool
    archived_at: datetime | None
    created_at: datetime
    updated_at: datetime


class WingCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    code: str = Field(min_length=1, max_length=64)
    total_floors: int = Field(default=1, ge=1, le=200)
    construction_progress_percent: Decimal = Field(
        default=Decimal("0.00"), ge=Decimal("0"), le=Decimal("100")
    )


class WingResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    company_id: uuid.UUID
    project_id: uuid.UUID
    name: str
    code: str
    total_floors: int
    construction_progress_percent: Decimal
    created_at: datetime
    updated_at: datetime


class FloorCreateRequest(BaseModel):
    floor_number: int = Field(ge=-10, le=200)
    label: str = Field(min_length=1, max_length=64)


class FloorResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    company_id: uuid.UUID
    project_id: uuid.UUID
    wing_id: uuid.UUID
    floor_number: int
    label: str
    created_at: datetime
    updated_at: datetime


class ProjectAssignmentRequest(BaseModel):
    user_id: uuid.UUID


class ProjectAssignmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    company_id: uuid.UUID
    project_id: uuid.UUID
    user_id: uuid.UUID
    assigned_by_user_id: uuid.UUID | None
    created_at: datetime


class PropertyUnitCreateRequest(BaseModel):
    project_id: uuid.UUID
    wing_id: uuid.UUID
    floor_id: uuid.UUID
    unit_number: str = Field(min_length=1, max_length=64)
    property_type: str = Field(min_length=2, max_length=64)
    carpet_area_sqft: Decimal = Field(gt=Decimal("0"))
    built_up_area_sqft: Decimal | None = Field(default=None, gt=Decimal("0"))
    facing: str | None = Field(default=None, max_length=64)
    description: str | None = Field(default=None, max_length=2000)
    approved_base_price: Decimal = Field(gt=Decimal("0"))
    additional_charges: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"))
    applicable_taxes: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"))
    construction_status: ConstructionStatus = "PLANNED"
    is_published: bool = False
    price_reason: str = Field(
        default="Initial builder-approved pricing", min_length=3, max_length=500
    )

    @field_validator(
        "approved_base_price",
        "additional_charges",
        "applicable_taxes",
        mode="after",
    )
    @classmethod
    def quantize_decimals(cls, val: Decimal) -> Decimal:
        return _quantize_money(val)

    @model_validator(mode="after")
    def validate_areas(self) -> "PropertyUnitCreateRequest":
        if (
            self.built_up_area_sqft is not None
            and self.built_up_area_sqft < self.carpet_area_sqft
        ):
            raise ValueError(
                "built_up_area_sqft must be greater than or equal to carpet_area_sqft."
            )
        return self


class PropertyUnitUpdateRequest(BaseModel):
    property_type: str | None = Field(default=None, min_length=2, max_length=64)
    carpet_area_sqft: Decimal | None = Field(default=None, gt=Decimal("0"))
    built_up_area_sqft: Decimal | None = Field(default=None, gt=Decimal("0"))
    facing: str | None = Field(default=None, max_length=64)
    description: str | None = Field(default=None, max_length=2000)
    construction_status: ConstructionStatus | None = None
    availability_status: Literal["AVAILABLE", "ON_HOLD"] | None = None
    is_published: bool | None = None


class PropertyPriceUpdateRequest(BaseModel):
    approved_base_price: Decimal = Field(gt=Decimal("0"))
    additional_charges: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"))
    applicable_taxes: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"))
    reason: str = Field(min_length=3, max_length=500)

    @field_validator(
        "approved_base_price",
        "additional_charges",
        "applicable_taxes",
        mode="after",
    )
    @classmethod
    def quantize_decimals(cls, val: Decimal) -> Decimal:
        return _quantize_money(val)


class PropertyUnitResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    company_id: uuid.UUID
    project_id: uuid.UUID
    wing_id: uuid.UUID
    floor_id: uuid.UUID
    unit_number: str
    property_type: str
    carpet_area_sqft: Decimal
    built_up_area_sqft: Decimal | None
    facing: str | None
    description: str | None
    approved_base_price: Decimal
    additional_charges: Decimal
    applicable_taxes: Decimal
    approved_total_price: Decimal
    pricing_version: int
    availability_status: str
    construction_status: str
    is_published: bool
    created_at: datetime
    updated_at: datetime


class PropertyPriceHistoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    company_id: uuid.UUID
    property_unit_id: uuid.UUID
    pricing_version: int
    old_base_price: Decimal | None
    new_base_price: Decimal
    old_additional_charges: Decimal | None
    new_additional_charges: Decimal
    old_applicable_taxes: Decimal | None
    new_applicable_taxes: Decimal
    old_total_price: Decimal | None
    new_total_price: Decimal
    change_reason: str
    changed_by_user_id: uuid.UUID
    created_at: datetime


class PaginatedProjectsResponse(BaseModel):
    items: list[ProjectResponse]
    total: int
    page: int
    page_size: int


class PaginatedPropertiesResponse(BaseModel):
    items: list[PropertyUnitResponse]
    total: int
    page: int
    page_size: int
