"""Tenant-scoped repositories for office networks, calls, events, and recordings."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.modules.calling.models import (
    AuthorizedOfficeNetwork,
    BusinessCall,
    CallRecording,
    CallStatusEvent,
    TelephonyProviderConfig,
)
from app.modules.crm.models import Customer, Lead
from app.modules.identity.models import EmployeeProfile, User

ACTIVE_CALL_STATUSES = (
    "INITIATED",
    "QUEUED",
    "RINGING",
    "SALESPERSON_ANSWERED",
    "IN_PROGRESS",
)


def list_office_networks(
    db: Session, *, company_id: uuid.UUID, active_only: bool = False
) -> list[AuthorizedOfficeNetwork]:
    stmt = select(AuthorizedOfficeNetwork).where(
        AuthorizedOfficeNetwork.company_id == company_id
    )
    if active_only:
        stmt = stmt.where(AuthorizedOfficeNetwork.is_active.is_(True))
    stmt = stmt.order_by(AuthorizedOfficeNetwork.created_at.desc())
    return list(db.scalars(stmt).all())


def get_office_network(
    db: Session, *, company_id: uuid.UUID, network_id: uuid.UUID
) -> AuthorizedOfficeNetwork | None:
    return db.scalar(
        select(AuthorizedOfficeNetwork).where(
            AuthorizedOfficeNetwork.id == network_id,
            AuthorizedOfficeNetwork.company_id == company_id,
        )
    )


def get_provider_config(
    db: Session, *, company_id: uuid.UUID
) -> TelephonyProviderConfig | None:
    return db.scalar(
        select(TelephonyProviderConfig).where(
            TelephonyProviderConfig.company_id == company_id
        )
    )


def get_call_by_id(
    db: Session,
    *,
    company_id: uuid.UUID,
    call_id: uuid.UUID,
    with_details: bool = True,
) -> BusinessCall | None:
    stmt = select(BusinessCall).where(
        BusinessCall.id == call_id,
        BusinessCall.company_id == company_id,
    )
    if with_details:
        stmt = stmt.options(
            joinedload(BusinessCall.events),
            joinedload(BusinessCall.recording),
        )
    return db.scalar(stmt)


def find_call_for_webhook(
    db: Session,
    *,
    provider_name: str,
    provider_call_sid: str | None,
    custom_call_id: uuid.UUID | None,
) -> BusinessCall | None:
    if provider_call_sid:
        call = db.scalar(
            select(BusinessCall)
            .options(joinedload(BusinessCall.recording))
            .where(
                BusinessCall.provider_name == provider_name,
                BusinessCall.provider_call_sid == provider_call_sid,
            )
        )
        if call is not None:
            return call
    if custom_call_id:
        return db.scalar(
            select(BusinessCall)
            .options(joinedload(BusinessCall.recording))
            .where(BusinessCall.id == custom_call_id)
        )
    return None


def find_by_idempotency_key(
    db: Session, *, company_id: uuid.UUID, idempotency_key: str
) -> BusinessCall | None:
    return db.scalar(
        select(BusinessCall)
        .options(joinedload(BusinessCall.events), joinedload(BusinessCall.recording))
        .where(
            BusinessCall.company_id == company_id,
            BusinessCall.idempotency_key == idempotency_key,
        )
    )


def find_recent_active_duplicate(
    db: Session,
    *,
    company_id: uuid.UUID,
    employee_id: uuid.UUID,
    customer_id: uuid.UUID,
    cooldown_seconds: int = 15,
) -> BusinessCall | None:
    cutoff = datetime.now(timezone.utc) - timedelta(seconds=cooldown_seconds)
    return db.scalar(
        select(BusinessCall).where(
            BusinessCall.company_id == company_id,
            BusinessCall.employee_id == employee_id,
            BusinessCall.customer_id == customer_id,
            BusinessCall.status.in_(ACTIVE_CALL_STATUSES),
            BusinessCall.created_at >= cutoff,
        )
    )


def get_status_event_by_key(
    db: Session, *, business_call_id: uuid.UUID, event_key: str
) -> CallStatusEvent | None:
    return db.scalar(
        select(CallStatusEvent).where(
            CallStatusEvent.business_call_id == business_call_id,
            CallStatusEvent.event_key == event_key,
        )
    )


def _apply_call_filters(
    stmt: Any,
    *,
    company_id: uuid.UUID,
    employee_id: uuid.UUID | None = None,
    customer_id: uuid.UUID | None = None,
    status_filter: str | None = None,
    recording_status: str | None = None,
    is_simulated: bool | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    search: str | None = None,
):
    stmt = stmt.where(BusinessCall.company_id == company_id)
    if employee_id is not None:
        stmt = stmt.where(BusinessCall.employee_id == employee_id)
    if customer_id is not None:
        stmt = stmt.where(BusinessCall.customer_id == customer_id)
    if status_filter:
        stmt = stmt.where(BusinessCall.status == status_filter.strip().upper())
    if recording_status:
        stmt = stmt.where(
            BusinessCall.recording_status == recording_status.strip().upper()
        )
    if is_simulated is not None:
        stmt = stmt.where(BusinessCall.is_simulated.is_(is_simulated))
    if date_from is not None:
        stmt = stmt.where(BusinessCall.initiated_at >= date_from)
    if date_to is not None:
        stmt = stmt.where(BusinessCall.initiated_at <= date_to)
    if search and search.strip():
        pattern = f"%{search.strip()}%"
        matching_cust_ids = select(Customer.id).where(
            Customer.company_id == company_id,
            or_(
                Customer.full_name.ilike(pattern),
                Customer.primary_phone.ilike(pattern),
            ),
        )
        stmt = stmt.where(
            or_(
                BusinessCall.provider_call_sid.ilike(pattern),
                BusinessCall.to_number.ilike(pattern),
                BusinessCall.customer_id.in_(matching_cust_ids),
            )
        )
    return stmt


def list_business_calls(
    db: Session,
    *,
    company_id: uuid.UUID,
    employee_id: uuid.UUID | None = None,
    customer_id: uuid.UUID | None = None,
    status_filter: str | None = None,
    recording_status: str | None = None,
    is_simulated: bool | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    search: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[BusinessCall], int]:
    stmt = _apply_call_filters(
        select(BusinessCall),
        company_id=company_id,
        employee_id=employee_id,
        customer_id=customer_id,
        status_filter=status_filter,
        recording_status=recording_status,
        is_simulated=is_simulated,
        date_from=date_from,
        date_to=date_to,
        search=search,
    )

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = list(
        db.scalars(
            stmt.options(joinedload(BusinessCall.recording))
            .order_by(BusinessCall.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .unique()
        .all()
    )
    return rows, total


def get_calling_summary(
    db: Session,
    *,
    company_id: uuid.UUID,
    employee_id: uuid.UUID | None = None,
    customer_id: uuid.UUID | None = None,
    status_filter: str | None = None,
    recording_status: str | None = None,
    is_simulated: bool | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    search: str | None = None,
) -> tuple[dict[str, int], list[dict[str, object]]]:
    """Compute exact aggregate calling metrics across all matching PostgreSQL records."""
    agg_stmt = _apply_call_filters(
        select(
            func.count(BusinessCall.id).label("total_calls"),
            func.coalesce(
                func.sum(
                    case(
                        (BusinessCall.status.in_(("COMPLETED", "IN_PROGRESS")), 1),
                        else_=0,
                    )
                ),
                0,
            ).label("connected_calls"),
            func.coalesce(
                func.sum(
                    case(
                        (
                            BusinessCall.status.in_(
                                ("FAILED", "NO_ANSWER", "BUSY", "CANCELED")
                            ),
                            1,
                        ),
                        else_=0,
                    )
                ),
                0,
            ).label("failed_and_unanswered_calls"),
            func.coalesce(
                func.sum(BusinessCall.conversation_duration_seconds), 0
            ).label("total_conversation_duration_seconds"),
            func.coalesce(func.sum(BusinessCall.duration_seconds), 0).label(
                "total_duration_seconds"
            ),
            func.coalesce(
                func.sum(
                    case((BusinessCall.recording_status == "STORED", 1), else_=0)
                ),
                0,
            ).label("available_recordings"),
            func.coalesce(
                func.sum(
                    case(
                        (BusinessCall.recording_status == "FAILED_DOWNLOAD", 1),
                        else_=0,
                    )
                ),
                0,
            ).label("failed_recording_downloads"),
            func.coalesce(
                func.sum(case((BusinessCall.is_simulated.is_(True), 1), else_=0)), 0
            ).label("simulated_calls"),
            func.coalesce(
                func.sum(case((BusinessCall.is_simulated.is_(False), 1), else_=0)), 0
            ).label("real_calls"),
        ),
        company_id=company_id,
        employee_id=employee_id,
        customer_id=customer_id,
        status_filter=status_filter,
        recording_status=recording_status,
        is_simulated=is_simulated,
        date_from=date_from,
        date_to=date_to,
        search=search,
    )
    totals_row = db.execute(agg_stmt).mappings().one()
    totals = {k: int(v or 0) for k, v in totals_row.items()}

    emp_stmt = _apply_call_filters(
        select(
            BusinessCall.employee_id,
            func.coalesce(EmployeeProfile.full_name, User.email).label("employee_name"),
            func.count(BusinessCall.id).label("total_calls"),
            func.coalesce(
                func.sum(
                    case(
                        (BusinessCall.status.in_(("COMPLETED", "IN_PROGRESS")), 1),
                        else_=0,
                    )
                ),
                0,
            ).label("connected_calls"),
            func.coalesce(
                func.sum(
                    case(
                        (
                            BusinessCall.status.in_(
                                ("FAILED", "NO_ANSWER", "BUSY", "CANCELED")
                            ),
                            1,
                        ),
                        else_=0,
                    )
                ),
                0,
            ).label("failed_or_unanswered"),
            func.coalesce(
                func.sum(BusinessCall.conversation_duration_seconds), 0
            ).label("total_conversation_duration_seconds"),
            func.coalesce(
                func.sum(
                    case((BusinessCall.recording_status == "STORED", 1), else_=0)
                ),
                0,
            ).label("available_recordings"),
        )
        .join(User, User.id == BusinessCall.employee_id)
        .outerjoin(EmployeeProfile, EmployeeProfile.user_id == User.id),
        company_id=company_id,
        employee_id=employee_id,
        customer_id=customer_id,
        status_filter=status_filter,
        recording_status=recording_status,
        is_simulated=is_simulated,
        date_from=date_from,
        date_to=date_to,
        search=search,
    ).group_by(BusinessCall.employee_id, EmployeeProfile.full_name, User.email).order_by(
        func.count(BusinessCall.id).desc()
    )

    breakdown = [
        {
            "employee_id": row["employee_id"],
            "employee_name": row["employee_name"],
            "total_calls": int(row["total_calls"] or 0),
            "connected_calls": int(row["connected_calls"] or 0),
            "failed_or_unanswered": int(row["failed_or_unanswered"] or 0),
            "total_conversation_duration_seconds": int(
                row["total_conversation_duration_seconds"] or 0
            ),
            "available_recordings": int(row["available_recordings"] or 0),
        }
        for row in db.execute(emp_stmt).mappings().all()
    ]
    return totals, breakdown


def resolve_name_maps(
    db: Session, *, company_id: uuid.UUID, calls: list[BusinessCall]
) -> tuple[dict[uuid.UUID, str], dict[uuid.UUID, str]]:
    if not calls:
        return {}, {}
    emp_ids = {c.employee_id for c in calls}
    cust_ids = {c.customer_id for c in calls}

    emp_rows = db.execute(
        select(User.id, EmployeeProfile.full_name, User.email)
        .outerjoin(EmployeeProfile, EmployeeProfile.user_id == User.id)
        .where(User.company_id == company_id, User.id.in_(emp_ids))
    ).all()
    emp_map = {
        uid: (fname or email) for uid, fname, email in emp_rows
    }

    cust_rows = db.execute(
        select(Customer.id, Customer.full_name).where(
            Customer.company_id == company_id, Customer.id.in_(cust_ids)
        )
    ).all()
    cust_map = {cid: name for cid, name in cust_rows}
    return emp_map, cust_map


def get_lead_for_call(
    db: Session,
    *,
    company_id: uuid.UUID,
    lead_id: uuid.UUID,
    customer_id: uuid.UUID,
    user_id: uuid.UUID,
    is_admin: bool,
) -> Lead | None:
    stmt = select(Lead).where(
        Lead.id == lead_id,
        Lead.company_id == company_id,
        Lead.customer_id == customer_id,
    )
    if not is_admin:
        stmt = stmt.where(Lead.assigned_to_user_id == user_id)
    return db.scalar(stmt)


def list_expired_recordings(
    db: Session, *, company_id: uuid.UUID, now: datetime
) -> list[CallRecording]:
    return list(
        db.scalars(
            select(CallRecording).where(
                CallRecording.company_id == company_id,
                CallRecording.status == "AVAILABLE",
                CallRecording.retention_expires_at.is_not(None),
                CallRecording.retention_expires_at <= now,
            )
        ).all()
    )
