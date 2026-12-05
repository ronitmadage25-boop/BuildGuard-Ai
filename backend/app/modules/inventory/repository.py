"""Tenant-scoped SQLAlchemy repositories for projects and inventory."""

from __future__ import annotations

import uuid
from decimal import Decimal

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.modules.construction.models import ProjectAssignment
from app.modules.inventory.models import (
    Project,
    ProjectFloor,
    ProjectWing,
    PropertyPriceHistory,
    PropertyUnit,
)


def get_project_in_company(
    db: Session,
    *,
    company_id: uuid.UUID,
    project_id: uuid.UUID,
) -> Project | None:
    return db.scalar(
        select(Project).where(
            Project.id == project_id,
            Project.company_id == company_id,
        )
    )


def get_wing_in_project(
    db: Session,
    *,
    company_id: uuid.UUID,
    project_id: uuid.UUID,
    wing_id: uuid.UUID,
) -> ProjectWing | None:
    return db.scalar(
        select(ProjectWing).where(
            ProjectWing.id == wing_id,
            ProjectWing.project_id == project_id,
            ProjectWing.company_id == company_id,
        )
    )


def get_floor_in_wing(
    db: Session,
    *,
    company_id: uuid.UUID,
    project_id: uuid.UUID,
    wing_id: uuid.UUID,
    floor_id: uuid.UUID,
) -> ProjectFloor | None:
    return db.scalar(
        select(ProjectFloor).where(
            ProjectFloor.id == floor_id,
            ProjectFloor.wing_id == wing_id,
            ProjectFloor.project_id == project_id,
            ProjectFloor.company_id == company_id,
        )
    )


def get_unit_in_company(
    db: Session,
    *,
    company_id: uuid.UUID,
    unit_id: uuid.UUID,
    for_update: bool = False,
) -> PropertyUnit | None:
    stmt = select(PropertyUnit).where(
        PropertyUnit.id == unit_id,
        PropertyUnit.company_id == company_id,
    )
    if for_update:
        stmt = stmt.with_for_update()
    return db.scalar(stmt)


def list_projects(
    db: Session,
    *,
    company_id: uuid.UUID,
    is_admin: bool,
    user_id: uuid.UUID,
    include_archived: bool = False,
    assigned_only: bool = False,
    status_filter: str | None = None,
    project_type: str | None = None,
    city: str | None = None,
    search: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[Project], int]:
    stmt = select(Project).where(Project.company_id == company_id)

    if not is_admin:
        stmt = stmt.where(
            Project.is_published.is_(True),
            Project.is_archived.is_(False),
        )
    elif not include_archived:
        stmt = stmt.where(Project.is_archived.is_(False))

    if assigned_only:
        assigned_proj_ids = select(ProjectAssignment.project_id).where(
            ProjectAssignment.company_id == company_id,
            ProjectAssignment.user_id == user_id,
        )
        stmt = stmt.where(Project.id.in_(assigned_proj_ids))

    if status_filter:
        stmt = stmt.where(Project.status == status_filter)
    if project_type:
        stmt = stmt.where(Project.project_type == project_type.strip().upper())
    if city:
        stmt = stmt.where(Project.city.ilike(f"%{city.strip()}%"))
    if search:
        term = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                Project.name.ilike(term),
                Project.code.ilike(term),
                Project.city.ilike(term),
            )
        )

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    items = (
        db.scalars(
            stmt.order_by(Project.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .all()
    )
    return list(items), int(total)


def list_properties(
    db: Session,
    *,
    company_id: uuid.UUID,
    is_admin: bool,
    project_id: uuid.UUID | None = None,
    wing_id: uuid.UUID | None = None,
    floor_id: uuid.UUID | None = None,
    property_type: str | None = None,
    availability_status: str | None = None,
    construction_status: str | None = None,
    min_price: Decimal | None = None,
    max_price: Decimal | None = None,
    search: str | None = None,
    sort_by: str = "newest",
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[PropertyUnit], int]:
    stmt = (
        select(PropertyUnit)
        .join(Project, Project.id == PropertyUnit.project_id)
        .where(
            PropertyUnit.company_id == company_id,
            Project.company_id == company_id,
        )
    )

    if not is_admin:
        stmt = stmt.where(
            PropertyUnit.is_published.is_(True),
            Project.is_published.is_(True),
            Project.is_archived.is_(False),
        )

    if project_id:
        stmt = stmt.where(PropertyUnit.project_id == project_id)
    if wing_id:
        stmt = stmt.where(PropertyUnit.wing_id == wing_id)
    if floor_id:
        stmt = stmt.where(PropertyUnit.floor_id == floor_id)
    if property_type:
        stmt = stmt.where(PropertyUnit.property_type.ilike(property_type.strip()))
    if availability_status:
        stmt = stmt.where(PropertyUnit.availability_status == availability_status)
    if construction_status:
        stmt = stmt.where(PropertyUnit.construction_status == construction_status)
    if min_price is not None:
        stmt = stmt.where(PropertyUnit.approved_total_price >= min_price)
    if max_price is not None:
        stmt = stmt.where(PropertyUnit.approved_total_price <= max_price)
    if search:
        term = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                PropertyUnit.unit_number.ilike(term),
                PropertyUnit.description.ilike(term),
                PropertyUnit.property_type.ilike(term),
            )
        )

    sort_map = {
        "price_asc": PropertyUnit.approved_total_price.asc(),
        "price_desc": PropertyUnit.approved_total_price.desc(),
        "unit_asc": PropertyUnit.unit_number.asc(),
        "newest": PropertyUnit.created_at.desc(),
    }
    order_clause = sort_map.get(sort_by, PropertyUnit.created_at.desc())

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    items = (
        db.scalars(
            stmt.order_by(order_clause)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .all()
    )
    return list(items), int(total)


def list_price_history(
    db: Session,
    *,
    company_id: uuid.UUID,
    unit_id: uuid.UUID,
) -> list[PropertyPriceHistory]:
    return list(
        db.scalars(
            select(PropertyPriceHistory)
            .where(
                PropertyPriceHistory.company_id == company_id,
                PropertyPriceHistory.property_unit_id == unit_id,
            )
            .order_by(PropertyPriceHistory.pricing_version.desc())
        ).all()
    )
