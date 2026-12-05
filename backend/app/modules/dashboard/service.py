"""Real PostgreSQL aggregation queries for Admin and Salesperson reporting."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.modules.bookings.models import Booking
from app.modules.crm.models import Customer, Lead
from app.modules.dashboard.schemas import (
    AdminDashboardSummaryResponse,
    SalespersonStatsSummary,
)
from app.modules.identity.models import EmployeeProfile, Role, User
from app.modules.inventory.models import Project, PropertyUnit

REVENUE_NOTE = (
    "booked_property_value_inr reflects committed contract value of APPROVED "
    "bookings and is distinct from collected_revenue_inr (payment collection is "
    "not implemented in Phase 4)."
)


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def get_salesperson_stats(
    db: Session,
    *,
    company_id: uuid.UUID,
    salesperson_id: uuid.UUID,
) -> SalespersonStatsSummary | None:
    user_row = db.execute(
        select(User.id, User.email, EmployeeProfile.full_name)
        .outerjoin(EmployeeProfile, EmployeeProfile.user_id == User.id)
        .where(
            User.id == salesperson_id,
            User.company_id == company_id,
        )
    ).first()
    if user_row is None:
        return None

    now = utc_now()
    lead_agg = db.execute(
        select(
            func.count(Lead.id),
            func.coalesce(
                func.sum(
                    case(
                        (Lead.status.notin_(["CONVERTED", "LOST"]), 1),
                        else_=0,
                    )
                ),
                0,
            ),
            func.coalesce(
                func.sum(case((Lead.status == "CONVERTED", 1), else_=0)),
                0,
            ),
            func.coalesce(
                func.sum(
                    case(
                        (
                            (Lead.status.notin_(["CONVERTED", "LOST"]))
                            & (Lead.next_follow_up_at >= now),
                            1,
                        ),
                        else_=0,
                    )
                ),
                0,
            ),
            func.coalesce(
                func.sum(
                    case(
                        (
                            (Lead.status.notin_(["CONVERTED", "LOST"]))
                            & (Lead.next_follow_up_at < now),
                            1,
                        ),
                        else_=0,
                    )
                ),
                0,
            ),
        ).where(
            Lead.company_id == company_id,
            Lead.assigned_to_user_id == salesperson_id,
        )
    ).one()

    booking_agg = db.execute(
        select(
            func.coalesce(
                func.sum(case((Booking.status == "PENDING_APPROVAL", 1), else_=0)),
                0,
            ),
            func.coalesce(
                func.sum(case((Booking.status == "APPROVED", 1), else_=0)),
                0,
            ),
            func.coalesce(
                func.sum(
                    case(
                        (Booking.status == "APPROVED", Booking.proposed_price),
                        else_=Decimal("0.00"),
                    )
                ),
                Decimal("0.00"),
            ),
        ).where(
            Booking.company_id == company_id,
            Booking.salesperson_id == salesperson_id,
        )
    ).one()

    return SalespersonStatsSummary(
        salesperson_id=user_row.id,
        full_name=user_row.full_name or user_row.email,
        email=user_row.email,
        assigned_leads_total=int(lead_agg[0] or 0),
        active_leads=int(lead_agg[1] or 0),
        converted_leads=int(lead_agg[2] or 0),
        upcoming_follow_ups=int(lead_agg[3] or 0),
        overdue_follow_ups=int(lead_agg[4] or 0),
        pending_bookings=int(booking_agg[0] or 0),
        approved_bookings=int(booking_agg[1] or 0),
        booked_property_value_inr=Decimal(booking_agg[2]).quantize(Decimal("0.01")),
        collected_revenue_inr=Decimal("0.00"),
    )


def get_admin_dashboard_summary(
    db: Session, *, company_id: uuid.UUID
) -> AdminDashboardSummaryResponse:
    now = utc_now()

    proj_agg = db.execute(
        select(
            func.count(Project.id),
            func.coalesce(
                func.sum(case((Project.is_published.is_(True), 1), else_=0)), 0
            ),
            func.coalesce(func.avg(Project.construction_progress_percent), Decimal("0.00")),
        ).where(
            Project.company_id == company_id,
            Project.is_archived.is_(False),
        )
    ).one()

    unit_agg = db.execute(
        select(
            func.count(PropertyUnit.id),
            func.coalesce(
                func.sum(case((PropertyUnit.availability_status == "AVAILABLE", 1), else_=0)),
                0,
            ),
            func.coalesce(
                func.sum(case((PropertyUnit.availability_status == "ON_HOLD", 1), else_=0)),
                0,
            ),
            func.coalesce(
                func.sum(case((PropertyUnit.availability_status == "RESERVED", 1), else_=0)),
                0,
            ),
            func.coalesce(
                func.sum(case((PropertyUnit.availability_status == "BOOKED", 1), else_=0)),
                0,
            ),
            func.coalesce(
                func.sum(case((PropertyUnit.availability_status == "SOLD", 1), else_=0)),
                0,
            ),
        ).where(PropertyUnit.company_id == company_id)
    ).one()

    total_customers = (
        db.scalar(
            select(func.count(Customer.id)).where(Customer.company_id == company_id)
        )
        or 0
    )

    lead_status_rows = db.execute(
        select(Lead.status, func.count(Lead.id))
        .where(Lead.company_id == company_id)
        .group_by(Lead.status)
    ).all()
    leads_by_status = {row[0]: int(row[1]) for row in lead_status_rows}
    active_leads = sum(
        cnt for st, cnt in leads_by_status.items() if st not in ("CONVERTED", "LOST")
    )

    followup_agg = db.execute(
        select(
            func.coalesce(
                func.sum(
                    case(
                        (
                            (Lead.status.notin_(["CONVERTED", "LOST"]))
                            & (Lead.next_follow_up_at >= now),
                            1,
                        ),
                        else_=0,
                    )
                ),
                0,
            ),
            func.coalesce(
                func.sum(
                    case(
                        (
                            (Lead.status.notin_(["CONVERTED", "LOST"]))
                            & (Lead.next_follow_up_at < now),
                            1,
                        ),
                        else_=0,
                    )
                ),
                0,
            ),
        ).where(Lead.company_id == company_id)
    ).one()

    booking_agg = db.execute(
        select(
            func.coalesce(
                func.sum(case((Booking.status == "PENDING_APPROVAL", 1), else_=0)), 0
            ),
            func.coalesce(
                func.sum(
                    case(
                        (Booking.status == "APPROVED", Booking.proposed_price),
                        else_=Decimal("0.00"),
                    )
                ),
                Decimal("0.00"),
            ),
            func.coalesce(
                func.sum(
                    case(
                        (Booking.status == "PENDING_APPROVAL", Booking.proposed_price),
                        else_=Decimal("0.00"),
                    )
                ),
                Decimal("0.00"),
            ),
            func.coalesce(
                func.sum(
                    case(
                        (
                            Booking.status.in_(["PENDING_APPROVAL", "APPROVED"]),
                            func.coalesce(Booking.booking_amount, Decimal("0.00")),
                        ),
                        else_=Decimal("0.00"),
                    )
                ),
                Decimal("0.00"),
            ),
        ).where(Booking.company_id == company_id)
    ).one()

    sales_user_ids = db.scalars(
        select(User.id)
        .join(Role, Role.id == User.role_id)
        .where(
            User.company_id == company_id,
            Role.name == "SALESPERSON",
        )
        .order_by(User.created_at.asc())
    ).all()

    breakdown: list[SalespersonStatsSummary] = []
    for uid in sales_user_ids:
        item = get_salesperson_stats(db, company_id=company_id, salesperson_id=uid)
        if item is not None:
            breakdown.append(item)

    return AdminDashboardSummaryResponse(
        total_projects=int(proj_agg[0] or 0),
        published_projects=int(proj_agg[1] or 0),
        total_units=int(unit_agg[0] or 0),
        available_units=int(unit_agg[1] or 0),
        on_hold_units=int(unit_agg[2] or 0),
        reserved_units=int(unit_agg[3] or 0),
        booked_units=int(unit_agg[4] or 0),
        sold_units=int(unit_agg[5] or 0),
        total_customers=int(total_customers),
        active_leads=int(active_leads),
        leads_by_status=leads_by_status,
        upcoming_follow_ups=int(followup_agg[0] or 0),
        overdue_follow_ups=int(followup_agg[1] or 0),
        pending_booking_approvals=int(booking_agg[0] or 0),
        average_construction_progress_percent=Decimal(proj_agg[2]).quantize(
            Decimal("0.01")
        ),
        booked_property_value_inr=Decimal(booking_agg[1]).quantize(Decimal("0.01")),
        pending_booking_value_inr=Decimal(booking_agg[2]).quantize(Decimal("0.01")),
        requested_booking_amount_inr=Decimal(booking_agg[3]).quantize(Decimal("0.01")),
        collected_revenue_inr=Decimal("0.00"),
        revenue_classification_note=REVENUE_NOTE,
        salesperson_breakdown=breakdown,
    )
