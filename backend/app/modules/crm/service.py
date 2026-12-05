"""Business logic for customer profiles, lead assignments, and follow-up tracking."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.modules.audit.service import record_audit_log
from app.modules.crm import repository
from app.modules.crm.models import Customer, Lead, LeadActivity
from app.modules.crm.schemas import (
    CustomerCreateRequest,
    CustomerUpdateRequest,
    LeadActivityCreateRequest,
    LeadAssignRequest,
    LeadCreateRequest,
    LeadUpdateRequest,
)
from app.modules.identity.models import Role, User
from app.modules.inventory.repository import (
    get_project_in_company,
    get_unit_in_company,
)

SALESPERSON_ALLOWED_STATUSES = {
    "NEW",
    "CONTACTED",
    "SITE_VISIT",
    "NEGOTIATION",
    "LOST",
}


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _validate_assignee_in_company(
    db: Session, *, company_id: uuid.UUID, user_id: uuid.UUID
) -> User:
    target = db.scalar(
        select(User)
        .options(joinedload(User.role))
        .join(Role, Role.id == User.role_id)
        .where(
            User.id == user_id,
            User.company_id == company_id,
            User.is_active.is_(True),
            User.status == "ACTIVE",
        )
    )
    if target is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Active assignee not found in your company.",
        )
    return target


def create_customer(
    db: Session,
    *,
    admin_user: User,
    payload: CustomerCreateRequest,
    ip_address: str,
    user_agent: str | None,
) -> Customer:
    customer = Customer(
        company_id=admin_user.company_id,
        full_name=payload.full_name.strip(),
        primary_phone=payload.primary_phone.strip(),
        alternate_phone=(
            payload.alternate_phone.strip() if payload.alternate_phone else None
        ),
        email=str(payload.email).strip().lower() if payload.email else None,
        address=payload.address.strip() if payload.address else None,
        budget_min=payload.budget_min,
        budget_max=payload.budget_max,
        preferred_location=(
            payload.preferred_location.strip() if payload.preferred_location else None
        ),
        preferred_property_type=(
            payload.preferred_property_type.strip().upper()
            if payload.preferred_property_type
            else None
        ),
        requirements=payload.requirements.strip() if payload.requirements else None,
        source=payload.source.strip().upper(),
        notes=payload.notes.strip() if payload.notes else None,
        contact_consent=payload.contact_consent,
        preferred_channel=payload.preferred_channel,
        created_by_user_id=admin_user.id,
    )
    db.add(customer)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A customer with this primary phone already exists in your company.",
        ) from exc

    record_audit_log(
        db,
        company_id=admin_user.company_id,
        actor_user_id=admin_user.id,
        actor_role=admin_user.role.name,
        action="CUSTOMER_CREATED",
        resource_type="customer",
        resource_id=str(customer.id),
        ip_address=ip_address,
        user_agent=user_agent,
    )
    db.commit()
    db.refresh(customer)
    return customer


def update_customer(
    db: Session,
    *,
    admin_user: User,
    customer_id: uuid.UUID,
    payload: CustomerUpdateRequest,
    ip_address: str,
    user_agent: str | None,
) -> Customer:
    customer = repository.get_customer_for_user(
        db,
        company_id=admin_user.company_id,
        customer_id=customer_id,
        is_admin=True,
        user_id=admin_user.id,
    )
    if customer is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Customer not found."
        )

    updates = payload.model_dump(exclude_unset=True)
    new_min = updates.get("budget_min", customer.budget_min)
    new_max = updates.get("budget_max", customer.budget_max)
    if new_min is not None and new_max is not None and new_max < new_min:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="budget_max must be >= budget_min.",
        )

    for key, val in updates.items():
        if key == "email" and val is not None:
            val = str(val).strip().lower()
        elif key in ("source", "preferred_property_type") and isinstance(val, str):
            val = val.strip().upper()
        elif isinstance(val, str):
            val = val.strip()
        setattr(customer, key, val)

    record_audit_log(
        db,
        company_id=admin_user.company_id,
        actor_user_id=admin_user.id,
        actor_role=admin_user.role.name,
        action="CUSTOMER_UPDATED",
        resource_type="customer",
        resource_id=str(customer.id),
        ip_address=ip_address,
        user_agent=user_agent,
        details={"updated_fields": sorted(updates.keys())},
    )
    db.commit()
    db.refresh(customer)
    return customer


def create_lead(
    db: Session,
    *,
    admin_user: User,
    payload: LeadCreateRequest,
    ip_address: str,
    user_agent: str | None,
) -> Lead:
    customer = repository.get_customer_for_user(
        db,
        company_id=admin_user.company_id,
        customer_id=payload.customer_id,
        is_admin=True,
        user_id=admin_user.id,
    )
    if customer is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Customer not found."
        )

    project_id = payload.interested_project_id
    if project_id is not None:
        if (
            get_project_in_company(
                db, company_id=admin_user.company_id, project_id=project_id
            )
            is None
        ):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Interested project not found.",
            )

    if payload.interested_unit_id is not None:
        unit = get_unit_in_company(
            db, company_id=admin_user.company_id, unit_id=payload.interested_unit_id
        )
        if unit is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Interested property unit not found.",
            )
        if project_id is not None and unit.project_id != project_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Property unit does not belong to the specified project.",
            )
        project_id = unit.project_id

    now = utc_now()
    assignee_id: uuid.UUID | None = None
    if payload.assigned_to_user_id is not None:
        assignee = _validate_assignee_in_company(
            db, company_id=admin_user.company_id, user_id=payload.assigned_to_user_id
        )
        assignee_id = assignee.id

    lead = Lead(
        company_id=admin_user.company_id,
        customer_id=customer.id,
        interested_project_id=project_id,
        interested_unit_id=payload.interested_unit_id,
        assigned_to_user_id=assignee_id,
        assigned_by_user_id=admin_user.id if assignee_id else None,
        assigned_at=now if assignee_id else None,
        priority=payload.priority,
        status="NEW",
        next_follow_up_at=payload.next_follow_up_at,
        notes=payload.notes.strip() if payload.notes else None,
        created_by_user_id=admin_user.id,
    )
    db.add(lead)
    db.flush()

    db.add(
        LeadActivity(
            company_id=admin_user.company_id,
            lead_id=lead.id,
            actor_user_id=admin_user.id,
            activity_type="LEAD_CREATED",
            new_status="NEW",
            note=lead.notes,
            follow_up_at=lead.next_follow_up_at,
        )
    )
    if assignee_id is not None:
        db.add(
            LeadActivity(
                company_id=admin_user.company_id,
                lead_id=lead.id,
                actor_user_id=admin_user.id,
                activity_type="ASSIGNED",
                note=f"Assigned to user {assignee_id}",
            )
        )

    record_audit_log(
        db,
        company_id=admin_user.company_id,
        actor_user_id=admin_user.id,
        actor_role=admin_user.role.name,
        action="LEAD_CREATED",
        resource_type="lead",
        resource_id=str(lead.id),
        ip_address=ip_address,
        user_agent=user_agent,
        details={
            "customer_id": str(customer.id),
            "assigned_to_user_id": str(assignee_id) if assignee_id else None,
        },
    )
    db.commit()
    db.refresh(lead)
    return lead


def assign_lead(
    db: Session,
    *,
    admin_user: User,
    lead_id: uuid.UUID,
    payload: LeadAssignRequest,
    ip_address: str,
    user_agent: str | None,
) -> Lead:
    lead = repository.get_lead_for_user(
        db,
        company_id=admin_user.company_id,
        lead_id=lead_id,
        is_admin=True,
        user_id=admin_user.id,
    )
    if lead is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Lead not found."
        )

    assignee = _validate_assignee_in_company(
        db, company_id=admin_user.company_id, user_id=payload.assigned_to_user_id
    )
    previous_assignee = lead.assigned_to_user_id
    lead.assigned_to_user_id = assignee.id
    lead.assigned_by_user_id = admin_user.id
    lead.assigned_at = utc_now()

    activity_type = "REASSIGNED" if previous_assignee else "ASSIGNED"
    db.add(
        LeadActivity(
            company_id=admin_user.company_id,
            lead_id=lead.id,
            actor_user_id=admin_user.id,
            activity_type=activity_type,
            note=payload.note.strip() if payload.note else f"Assigned to {assignee.email}",
        )
    )

    record_audit_log(
        db,
        company_id=admin_user.company_id,
        actor_user_id=admin_user.id,
        actor_role=admin_user.role.name,
        action=f"LEAD_{activity_type}",
        resource_type="lead",
        resource_id=str(lead.id),
        ip_address=ip_address,
        user_agent=user_agent,
        details={
            "previous_assignee_id": str(previous_assignee) if previous_assignee else None,
            "new_assignee_id": str(assignee.id),
        },
    )
    db.commit()
    db.refresh(lead)
    return lead


def update_lead(
    db: Session,
    *,
    current_user: User,
    lead_id: uuid.UUID,
    payload: LeadUpdateRequest,
    ip_address: str,
    user_agent: str | None,
) -> Lead:
    is_admin = current_user.role.name == "ADMIN"
    lead = repository.get_lead_for_user(
        db,
        company_id=current_user.company_id,
        lead_id=lead_id,
        is_admin=is_admin,
        user_id=current_user.id,
    )
    if lead is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Lead not found."
        )

    updates = payload.model_dump(exclude_unset=True)
    if "status" in updates and updates["status"] is not None:
        new_status = updates["status"]
        if not is_admin and new_status not in SALESPERSON_ALLOWED_STATUSES:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Salespersons cannot directly set lead status to {new_status}.",
            )
        if new_status != lead.status:
            prev_status = lead.status
            lead.status = new_status
            db.add(
                LeadActivity(
                    company_id=current_user.company_id,
                    lead_id=lead.id,
                    actor_user_id=current_user.id,
                    activity_type="STATUS_CHANGED",
                    previous_status=prev_status,
                    new_status=new_status,
                    note=updates.get("notes"),
                )
            )

    if "priority" in updates and updates["priority"] is not None:
        lead.priority = updates["priority"]

    if "next_follow_up_at" in updates:
        lead.next_follow_up_at = updates["next_follow_up_at"]
        if lead.next_follow_up_at is not None:
            db.add(
                LeadActivity(
                    company_id=current_user.company_id,
                    lead_id=lead.id,
                    actor_user_id=current_user.id,
                    activity_type="FOLLOW_UP_SCHEDULED",
                    follow_up_at=lead.next_follow_up_at,
                    note="Follow-up schedule updated",
                )
            )

    if "notes" in updates:
        lead.notes = updates["notes"].strip() if updates["notes"] else None

    record_audit_log(
        db,
        company_id=current_user.company_id,
        actor_user_id=current_user.id,
        actor_role=current_user.role.name,
        action="LEAD_UPDATED",
        resource_type="lead",
        resource_id=str(lead.id),
        ip_address=ip_address,
        user_agent=user_agent,
        details={"updated_fields": sorted(updates.keys())},
    )
    db.commit()
    db.refresh(lead)
    return lead


def add_lead_activity(
    db: Session,
    *,
    current_user: User,
    lead_id: uuid.UUID,
    payload: LeadActivityCreateRequest,
    ip_address: str,
    user_agent: str | None,
) -> LeadActivity:
    is_admin = current_user.role.name == "ADMIN"
    lead = repository.get_lead_for_user(
        db,
        company_id=current_user.company_id,
        lead_id=lead_id,
        is_admin=is_admin,
        user_id=current_user.id,
    )
    if lead is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Lead not found."
        )

    if payload.follow_up_at is not None:
        lead.next_follow_up_at = payload.follow_up_at
    elif payload.activity_type == "FOLLOW_UP_COMPLETED":
        lead.next_follow_up_at = None

    activity = LeadActivity(
        company_id=current_user.company_id,
        lead_id=lead.id,
        actor_user_id=current_user.id,
        activity_type=payload.activity_type,
        note=payload.note.strip(),
        follow_up_at=payload.follow_up_at,
    )
    db.add(activity)

    record_audit_log(
        db,
        company_id=current_user.company_id,
        actor_user_id=current_user.id,
        actor_role=current_user.role.name,
        action="LEAD_ACTIVITY_ADDED",
        resource_type="lead",
        resource_id=str(lead.id),
        ip_address=ip_address,
        user_agent=user_agent,
        details={"activity_type": payload.activity_type},
    )
    db.commit()
    db.refresh(activity)
    return activity
