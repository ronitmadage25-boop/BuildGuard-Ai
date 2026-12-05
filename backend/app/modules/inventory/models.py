"""SQLAlchemy models for hierarchical projects, inventory, and immutable pricing."""

from __future__ import annotations

import uuid
from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Project(Base):
    """Real estate development project scoped strictly to one builder company."""

    __tablename__ = "projects"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("companies.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    code: Mapped[str] = mapped_column(String(64), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    address: Mapped[str] = mapped_column(String(500), nullable=False)
    city: Mapped[str] = mapped_column(String(120), nullable=False)
    state: Mapped[str] = mapped_column(String(120), nullable=False)
    pin_code: Mapped[str] = mapped_column(String(16), nullable=False)
    rera_number: Mapped[str | None] = mapped_column(String(120), nullable=True)
    project_type: Mapped[str] = mapped_column(
        String(64), nullable=False, default="RESIDENTIAL", server_default="RESIDENTIAL"
    )
    start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    expected_completion_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="PLANNED", server_default="PLANNED"
    )
    construction_progress_percent: Mapped[Decimal] = mapped_column(
        Numeric(5, 2),
        nullable=False,
        default=Decimal("0.00"),
        server_default=text("0.00"),
    )
    is_published: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    is_archived: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    archived_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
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

    wings: Mapped[list["ProjectWing"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )

    __table_args__ = (
        UniqueConstraint("company_id", "code", name="uq_projects_company_code"),
        CheckConstraint(
            "status IN ('PLANNED', 'UNDER_CONSTRUCTION', 'COMPLETED', 'ON_HOLD')",
            name="projects_status_valid",
        ),
        CheckConstraint(
            "construction_progress_percent >= 0 AND construction_progress_percent <= 100",
            name="projects_progress_range",
        ),
        Index(
            "ix_projects_company_visibility",
            "company_id",
            "is_archived",
            "is_published",
            "status",
        ),
    )


class ProjectWing(Base):
    """Building or wing inside a project."""

    __tablename__ = "project_wings"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("companies.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    project_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    code: Mapped[str] = mapped_column(String(64), nullable=False)
    total_floors: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, server_default=text("1")
    )
    construction_progress_percent: Mapped[Decimal] = mapped_column(
        Numeric(5, 2),
        nullable=False,
        default=Decimal("0.00"),
        server_default=text("0.00"),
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

    project: Mapped[Project] = relationship(back_populates="wings")
    floors: Mapped[list["ProjectFloor"]] = relationship(
        back_populates="wing", cascade="all, delete-orphan"
    )

    __table_args__ = (
        UniqueConstraint(
            "company_id", "project_id", "code", name="uq_project_wings_company_proj_code"
        ),
        CheckConstraint("total_floors >= 1", name="project_wings_floors_positive"),
        CheckConstraint(
            "construction_progress_percent >= 0 AND construction_progress_percent <= 100",
            name="project_wings_progress_range",
        ),
    )


class ProjectFloor(Base):
    """Floor inside a building/wing."""

    __tablename__ = "project_floors"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("companies.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    project_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    wing_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("project_wings.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    floor_number: Mapped[int] = mapped_column(Integer, nullable=False)
    label: Mapped[str] = mapped_column(String(64), nullable=False)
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

    wing: Mapped[ProjectWing] = relationship(back_populates="floors")
    units: Mapped[list["PropertyUnit"]] = relationship(
        back_populates="floor", cascade="all, delete-orphan"
    )

    __table_args__ = (
        UniqueConstraint("wing_id", "floor_number", name="uq_project_floors_wing_number"),
    )


class PropertyUnit(Base):
    """Individual sellable property unit with exact Decimal INR pricing."""

    __tablename__ = "property_units"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("companies.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    project_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    wing_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("project_wings.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    floor_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("project_floors.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    unit_number: Mapped[str] = mapped_column(String(64), nullable=False)
    property_type: Mapped[str] = mapped_column(String(64), nullable=False)
    carpet_area_sqft: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    built_up_area_sqft: Mapped[Decimal | None] = mapped_column(
        Numeric(10, 2), nullable=True
    )
    facing: Mapped[str | None] = mapped_column(String(64), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    approved_base_price: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    additional_charges: Mapped[Decimal] = mapped_column(
        Numeric(14, 2),
        nullable=False,
        default=Decimal("0.00"),
        server_default=text("0.00"),
    )
    applicable_taxes: Mapped[Decimal] = mapped_column(
        Numeric(14, 2),
        nullable=False,
        default=Decimal("0.00"),
        server_default=text("0.00"),
    )
    approved_total_price: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    pricing_version: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, server_default=text("1")
    )

    availability_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="AVAILABLE", server_default="AVAILABLE"
    )
    construction_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="PLANNED", server_default="PLANNED"
    )
    is_published: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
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

    floor: Mapped[ProjectFloor] = relationship(back_populates="units")
    price_history: Mapped[list["PropertyPriceHistory"]] = relationship(
        back_populates="property_unit", order_by="PropertyPriceHistory.pricing_version.desc()"
    )

    __table_args__ = (
        UniqueConstraint(
            "floor_id", "unit_number", name="uq_property_units_floor_unit_number"
        ),
        CheckConstraint("carpet_area_sqft > 0", name="property_units_carpet_positive"),
        CheckConstraint(
            "built_up_area_sqft IS NULL OR built_up_area_sqft >= carpet_area_sqft",
            name="property_units_built_up_valid",
        ),
        CheckConstraint("approved_base_price > 0", name="property_units_base_price_pos"),
        CheckConstraint(
            "additional_charges >= 0", name="property_units_charges_non_neg"
        ),
        CheckConstraint("applicable_taxes >= 0", name="property_units_taxes_non_neg"),
        CheckConstraint("approved_total_price > 0", name="property_units_total_price_pos"),
        CheckConstraint(
            "availability_status IN ('AVAILABLE', 'ON_HOLD', 'RESERVED', 'BOOKED', 'SOLD')",
            name="property_units_availability_valid",
        ),
        CheckConstraint(
            "construction_status IN ('PLANNED', 'IN_PROGRESS', 'FINISHING', 'READY_FOR_POSSESSION')",
            name="property_units_construction_valid",
        ),
        Index(
            "ix_property_units_company_status",
            "company_id",
            "project_id",
            "availability_status",
            "is_published",
        ),
    )


class PropertyPriceHistory(Base):
    """Immutable audit ledger of builder-approved unit price changes."""

    __tablename__ = "property_price_history"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("companies.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    property_unit_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("property_units.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    pricing_version: Mapped[int] = mapped_column(Integer, nullable=False)
    old_base_price: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    new_base_price: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    old_additional_charges: Mapped[Decimal | None] = mapped_column(
        Numeric(14, 2), nullable=True
    )
    new_additional_charges: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    old_applicable_taxes: Mapped[Decimal | None] = mapped_column(
        Numeric(14, 2), nullable=True
    )
    new_applicable_taxes: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    old_total_price: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    new_total_price: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    change_reason: Mapped[str] = mapped_column(String(500), nullable=False)
    changed_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=text("now()")
    )

    property_unit: Mapped[PropertyUnit] = relationship(back_populates="price_history")

    __table_args__ = (
        UniqueConstraint(
            "property_unit_id",
            "pricing_version",
            name="uq_price_history_unit_version",
        ),
    )
