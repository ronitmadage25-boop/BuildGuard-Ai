"""Pydantic v2 DTOs for construction milestones, progress updates, and media."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

MilestoneStatus = Literal["NOT_STARTED", "IN_PROGRESS", "COMPLETED", "DELAYED"]


class MilestoneCreateRequest(BaseModel):
    project_id: uuid.UUID
    wing_id: uuid.UUID | None = None
    name: str = Field(min_length=2, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    target_date: date | None = None
    completion_percent: Decimal = Field(
        default=Decimal("0.00"), ge=Decimal("0"), le=Decimal("100")
    )
    status: MilestoneStatus = "NOT_STARTED"
    sort_order: int = Field(default=0, ge=0, le=1000)


class MilestoneUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    target_date: date | None = None
    completion_percent: Decimal | None = Field(
        default=None, ge=Decimal("0"), le=Decimal("100")
    )
    status: MilestoneStatus | None = None
    sort_order: int | None = Field(default=None, ge=0, le=1000)


class MilestoneResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    company_id: uuid.UUID
    project_id: uuid.UUID
    wing_id: uuid.UUID | None
    name: str
    description: str | None
    target_date: date | None
    completion_percent: Decimal
    status: str
    sort_order: int
    created_at: datetime
    updated_at: datetime


class ConstructionUpdateCreateRequest(BaseModel):
    project_id: uuid.UUID
    wing_id: uuid.UUID | None = None
    milestone_id: uuid.UUID | None = None
    title: str = Field(min_length=2, max_length=200)
    description: str = Field(min_length=3, max_length=4000)
    update_date: date
    progress_percent: Decimal = Field(ge=Decimal("0"), le=Decimal("100"))
    publish_immediately: bool = False


class ConstructionUpdateReviewRequest(BaseModel):
    publish: bool = True
    review_notes: str | None = Field(default=None, max_length=500)


class ConstructionMediaResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    company_id: uuid.UUID
    construction_update_id: uuid.UUID
    uploaded_by_user_id: uuid.UUID
    storage_backend: str
    original_filename: str
    mime_type: str
    size_bytes: int
    sha256_checksum: str
    created_at: datetime


class ConstructionUpdateResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    company_id: uuid.UUID
    project_id: uuid.UUID
    wing_id: uuid.UUID | None
    milestone_id: uuid.UUID | None
    title: str
    description: str
    update_date: date
    progress_percent: Decimal
    submitted_by_user_id: uuid.UUID
    approval_status: str
    is_published: bool
    reviewed_by_user_id: uuid.UUID | None
    reviewed_at: datetime | None
    review_notes: str | None
    media_items: list[ConstructionMediaResponse] = []
    created_at: datetime
    updated_at: datetime
