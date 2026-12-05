"""Tenant-scoped repositories for customers and leads."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import case, exists, func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.modules.crm.models import Customer, Lead


def get_customer_for_user(
    db: Session,
    *,
    company_id: uuid.UUID,
    customer_id: uuid.UUID,
    is_admin: bool,
    user_id: uuid.UUID,
) -> Customer | None:
    stmt = select(Customer).where(
        Customer.id == customer_id,
        Customer.company_id == company_id,
    )
    if not is_admin:
        stmt = stmt.where(
            exists(
                select(Lead.id).where(
                    Lead.company_id == company_id,
                    Lead.customer_id == Customer.id,
                    Lead.assigned_to_user_id == user_id,
                )
            )
        )
    return db.scalar(stmt)


def list_customers(
    db: Session,
    *,
    company_id: uuid.UUID,
    is_admin: bool,
    user_id: uuid.UUID,
    source: str | None = None,
    search: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[Customer], int]:
    stmt = select(Customer).where(Customer.company_id == company_id)

    if not is_admin:
        stmt = stmt.where(
            exists(
                select(Lead.id).where(
                    Lead.company_id == company_id,
                    Lead.customer_id == Customer.id,
                    Lead.assigned_to_user_id == user_id,
                )
            )
        )

    if source:
        stmt = stmt.where(Customer.source == source.strip().upper())
    if search:
        term = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                Customer.full_name.ilike(term),
                Customer.primary_phone.ilike(term),
                Customer.email.ilike(term),
                Customer.preferred_location.ilike(term),
            )
        )

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    items = (
        db.scalars(
            stmt.order_by(Customer.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .all()
    )
    return list(items), int(total)


def get_lead_for_user(
    db: Session,
    *,
    company_id: uuid.UUID,
    lead_id: uuid.UUID,
    is_admin: bool,
    user_id: uuid.UUID,
    include_details: bool = False,
) -> Lead | None:
    stmt = select(Lead).where(
        Lead.id == lead_id,
        Lead.company_id == company_id,
    )
    if include_details:
        stmt = stmt.options(joinedload(Lead.customer), joinedload(Lead.activities))
    if not is_admin:
        stmt = stmt.where(Lead.assigned_to_user_id == user_id)
    return db.scalar(stmt)


def list_leads(
    db: Session,
    *,
    company_id: uuid.UUID,
    is_admin: bool,
    user_id: uuid.UUID,
    status_filter: str | None = None,
    priority: str | None = None,
    assigned_to_user_id: uuid.UUID | None = None,
    project_id: uuid.UUID | None = None,
    follow_up_before: datetime | None = None,
    follow_up_after: datetime | None = None,
    search: str | None = None,
    sort_by: str = "newest",
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[Lead], int]:
    stmt = (
        select(Lead)
        .join(Customer, Customer.id == Lead.customer_id)
        .where(
            Lead.company_id == company_id,
            Customer.company_id == company_id,
        )
    )

    if not is_admin:
        stmt = stmt.where(Lead.assigned_to_user_id == user_id)
    elif assigned_to_user_id is not None:
        stmt = stmt.where(Lead.assigned_to_user_id == assigned_to_user_id)

    if status_filter:
        stmt = stmt.where(Lead.status == status_filter)
    if priority:
        stmt = stmt.where(Lead.priority == priority)
    if project_id:
        stmt = stmt.where(Lead.interested_project_id == project_id)
    if follow_up_before:
        stmt = stmt.where(Lead.next_follow_up_at <= follow_up_before)
    if follow_up_after:
        stmt = stmt.where(Lead.next_follow_up_at >= follow_up_after)
    if search:
        term = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                Customer.full_name.ilike(term),
                Customer.primary_phone.ilike(term),
                Lead.notes.ilike(term),
            )
        )

    priority_rank = case(
        (Lead.priority == "HIGH", 3),
        (Lead.priority == "MEDIUM", 2),
        else_=1,
    )
    sort_map = {
        "newest": Lead.created_at.desc(),
        "follow_up_asc": Lead.next_follow_up_at.asc().nullslast(),
        "priority_desc": priority_rank.desc(),
    }
    order_clause = sort_map.get(sort_by, Lead.created_at.desc())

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
