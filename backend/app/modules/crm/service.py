"""Business logic for customer profiles, lead assignments, and follow-up tracking."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.modules.audit.service import record_audit_log
from app.modules.calling.network import normalize_phone_e164
from app.modules.crm import repository
from app.modules.crm.models import Customer, Lead, LeadActivity
from app.modules.crm.schemas import (
    CustomerAssignRequest,
    CustomerCreateRequest,
    CustomerResponse,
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


def build_customer_responses(
    db: Session,
    *,
    company_id: uuid.UUID,
    customers: list[Customer],
    initial_lead_ids: dict[uuid.UUID, uuid.UUID] | None = None,
) -> list[CustomerResponse]:
    user_ids: set[uuid.UUID] = set()
    for cust in customers:
        if cust.created_by_user_id:
            user_ids.add(cust.created_by_user_id)
        if cust.assigned_to_user_id:
            user_ids.add(cust.assigned_to_user_id)
    name_map = repository.resolve_crm_user_names(
        db, company_id=company_id, user_ids=user_ids
    )
    results: list[CustomerResponse] = []
    for cust in customers:
        dto = CustomerResponse.model_validate(cust)
        dto.created_by_name = (
            name_map.get(cust.created_by_user_id) if cust.created_by_user_id else None
        )
        dto.assigned_to_name = (
            name_map.get(cust.assigned_to_user_id) if cust.assigned_to_user_id else None
        )
        if initial_lead_ids and cust.id in initial_lead_ids:
            dto.initial_lead_id = initial_lead_ids[cust.id]
        results.append(dto)
    return results


def _validate_project_and_unit_for_lead(
    db: Session,
    *,
    company_id: uuid.UUID,
    interested_project_id: uuid.UUID | None,
    interested_unit_id: uuid.UUID | None,
) -> uuid.UUID | None:
    project_id = interested_project_id
    if project_id is not None:
        if get_project_in_company(db, company_id=company_id, project_id=project_id) is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Interested project not found.",
            )

    if interested_unit_id is not None:
        unit = get_unit_in_company(db, company_id=company_id, unit_id=interested_unit_id)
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
    return project_id


def _create_lead_entity(
    db: Session,
    *,
    company_id: uuid.UUID,
    actor_user: User,
    customer_id: uuid.UUID,
    project_id: uuid.UUID | None,
    unit_id: uuid.UUID | None,
    assignee_id: uuid.UUID | None,
    priority: str,
    next_follow_up_at: datetime | None,
    notes: str | None,
    ip_address: str,
    user_agent: str | None,
) -> Lead:
    now = utc_now()
    lead = Lead(
        company_id=company_id,
        customer_id=customer_id,
        interested_project_id=project_id,
        interested_unit_id=unit_id,
        assigned_to_user_id=assignee_id,
        assigned_by_user_id=actor_user.id if assignee_id else None,
        assigned_at=now if assignee_id else None,
        priority=priority,
        status="NEW",
        next_follow_up_at=next_follow_up_at,
        notes=notes.strip() if notes else None,
        created_by_user_id=actor_user.id,
    )
    db.add(lead)
    db.flush()

    db.add(
        LeadActivity(
            company_id=company_id,
            lead_id=lead.id,
            actor_user_id=actor_user.id,
            activity_type="LEAD_CREATED",
            new_status="NEW",
            note=lead.notes,
            follow_up_at=lead.next_follow_up_at,
        )
    )
    if assignee_id is not None:
        db.add(
            LeadActivity(
                company_id=company_id,
                lead_id=lead.id,
                actor_user_id=actor_user.id,
                activity_type="ASSIGNED",
                note=f"Assigned to user {assignee_id}",
            )
        )

    record_audit_log(
        db,
        company_id=company_id,
        actor_user_id=actor_user.id,
        actor_role=actor_user.role.name,
        action="LEAD_CREATED",
        resource_type="lead",
        resource_id=str(lead.id),
        ip_address=ip_address,
        user_agent=user_agent,
        details={
            "customer_id": str(customer_id),
            "assigned_to_user_id": str(assignee_id) if assignee_id else None,
        },
    )
    return lead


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
    actor_user: User,
    payload: CustomerCreateRequest,
    ip_address: str,
    user_agent: str | None,
) -> tuple[Customer, uuid.UUID | None]:
    is_admin = actor_user.role.name == "ADMIN"
    normalized_phone = normalize_phone_e164(
        payload.primary_phone, field_label="Customer primary"
    )
    alt_phone: str | None = None
    if payload.alternate_phone and payload.alternate_phone.strip():
        alt_phone = normalize_phone_e164(
            payload.alternate_phone, field_label="Alternative"
        )

    # Privacy-safe duplicate detection scoped to the company
    existing = repository.get_customer_by_primary_phone(
        db, company_id=actor_user.company_id, primary_phone=normalized_phone
    )
    if existing is not None:
        owned_by_caller = is_admin or repository.is_customer_accessible_by_salesperson(
            db,
            company_id=actor_user.company_id,
            customer=existing,
            user_id=actor_user.id,
        )
        record_audit_log(
            db,
            company_id=actor_user.company_id,
            actor_user_id=actor_user.id,
            actor_role=actor_user.role.name,
            action="CUSTOMER_DUPLICATE_PHONE_DETECTED",
            resource_type="customer",
            ip_address=ip_address,
            user_agent=user_agent,
            details={"owned_by_caller": owned_by_caller},
        )
        db.commit()
        if owned_by_caller:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "DUPLICATE_CUSTOMER_PHONE",
                    "message": "A customer with this phone number already exists in your company.",
                    "owned_by_caller": True,
                    "existing_customer_id": str(existing.id),
                },
            )
        # Never expose another salesperson's customer fields or IDs on collision
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "DUPLICATE_CUSTOMER_PHONE",
                "message": "A customer with this phone number already exists under another representative in your company.",
                "owned_by_caller": False,
            },
        )

    now = utc_now()
    if not is_admin:
        if (
            payload.assigned_to_user_id is not None
            and payload.assigned_to_user_id != actor_user.id
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Salespersons cannot create customers assigned to another user.",
            )
        assignee_id: uuid.UUID | None = actor_user.id
        should_create_lead = True
    else:
        assignee_id = None
        if payload.assigned_to_user_id is not None:
            assignee = _validate_assignee_in_company(
                db,
                company_id=actor_user.company_id,
                user_id=payload.assigned_to_user_id,
            )
            assignee_id = assignee.id
        should_create_lead = bool(
            payload.create_lead
            or payload.interested_project_id
            or payload.interested_unit_id
            or payload.next_follow_up_at
            or payload.assigned_to_user_id
        )

    project_id = _validate_project_and_unit_for_lead(
        db,
        company_id=actor_user.company_id,
        interested_project_id=payload.interested_project_id,
        interested_unit_id=payload.interested_unit_id,
    )

    customer = Customer(
        company_id=actor_user.company_id,
        full_name=payload.full_name.strip(),
        primary_phone=normalized_phone,
        alternate_phone=alt_phone,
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
        purchase_purpose=payload.purchase_purpose,
        expected_purchase_timeline=(
            payload.expected_purchase_timeline.strip()
            if payload.expected_purchase_timeline
            else None
        ),
        requirements=payload.requirements.strip() if payload.requirements else None,
        source=payload.source.strip().upper(),
        notes=payload.notes.strip() if payload.notes else None,
        contact_consent=payload.contact_consent,
        preferred_channel=payload.preferred_channel,
        assigned_to_user_id=assignee_id,
        assigned_by_user_id=actor_user.id if assignee_id else None,
        assigned_at=now if assignee_id else None,
        created_by_user_id=actor_user.id,
    )
    db.add(customer)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "DUPLICATE_CUSTOMER_PHONE",
                "message": "A customer with this phone number already exists in your company.",
                "owned_by_caller": False,
            },
        ) from exc

    initial_lead: Lead | None = None
    if should_create_lead:
        initial_lead = _create_lead_entity(
            db,
            company_id=actor_user.company_id,
            actor_user=actor_user,
            customer_id=customer.id,
            project_id=project_id,
            unit_id=payload.interested_unit_id,
            assignee_id=assignee_id,
            priority=payload.priority,
            next_follow_up_at=payload.next_follow_up_at,
            notes=payload.lead_notes or payload.notes,
            ip_address=ip_address,
            user_agent=user_agent,
        )

    record_audit_log(
        db,
        company_id=actor_user.company_id,
        actor_user_id=actor_user.id,
        actor_role=actor_user.role.name,
        action="CUSTOMER_CREATED",
        resource_type="customer",
        resource_id=str(customer.id),
        ip_address=ip_address,
        user_agent=user_agent,
        details={
            "self_created_by_salesperson": not is_admin,
            "assigned_to_user_id": str(assignee_id) if assignee_id else None,
            "initial_lead_id": str(initial_lead.id) if initial_lead else None,
        },
    )
    db.commit()
    db.refresh(customer)
    return customer, (initial_lead.id if initial_lead else None)


def update_customer(
    db: Session,
    *,
    actor_user: User,
    customer_id: uuid.UUID,
    payload: CustomerUpdateRequest,
    ip_address: str,
    user_agent: str | None,
) -> Customer:
    is_admin = actor_user.role.name == "ADMIN"
    customer = repository.get_customer_for_user(
        db,
        company_id=actor_user.company_id,
        customer_id=customer_id,
        is_admin=is_admin,
        user_id=actor_user.id,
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

    if "alternate_phone" in updates:
        raw_alt = updates["alternate_phone"]
        updates["alternate_phone"] = (
            normalize_phone_e164(raw_alt, field_label="Alternative")
            if raw_alt and raw_alt.strip()
            else None
        )

    for key, val in updates.items():
        if key == "email" and val is not None:
            val = str(val).strip().lower()
        elif key in ("source", "preferred_property_type") and isinstance(val, str):
            val = val.strip().upper() if val.strip() else None
        elif isinstance(val, str):
            val = val.strip() or None
        setattr(customer, key, val)

    record_audit_log(
        db,
        company_id=actor_user.company_id,
        actor_user_id=actor_user.id,
        actor_role=actor_user.role.name,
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


def assign_customer(
    db: Session,
    *,
    admin_user: User,
    customer_id: uuid.UUID,
    payload: CustomerAssignRequest,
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

    assignee = _validate_assignee_in_company(
        db, company_id=admin_user.company_id, user_id=payload.assigned_to_user_id
    )
    previous_assignee = customer.assigned_to_user_id
    now = utc_now()
    customer.assigned_to_user_id = assignee.id
    customer.assigned_by_user_id = admin_user.id
    customer.assigned_at = now

    reassigned_leads = 0
    if payload.reassign_open_leads:
        open_leads = db.scalars(
            select(Lead).where(
                Lead.company_id == admin_user.company_id,
                Lead.customer_id == customer.id,
                Lead.status.notin_(["CONVERTED", "LOST"]),
            )
        ).all()
        for lead in open_leads:
            prev_lead_owner = lead.assigned_to_user_id
            if prev_lead_owner == assignee.id:
                continue
            lead.assigned_to_user_id = assignee.id
            lead.assigned_by_user_id = admin_user.id
            lead.assigned_at = now
            reassigned_leads += 1
            db.add(
                LeadActivity(
                    company_id=admin_user.company_id,
                    lead_id=lead.id,
                    actor_user_id=admin_user.id,
                    activity_type="REASSIGNED" if prev_lead_owner else "ASSIGNED",
                    note=payload.note.strip()
                    if payload.note
                    else f"Customer reassigned to {assignee.email}",
                )
            )

    action = "CUSTOMER_REASSIGNED" if previous_assignee else "CUSTOMER_ASSIGNED"
    record_audit_log(
        db,
        company_id=admin_user.company_id,
        actor_user_id=admin_user.id,
        actor_role=admin_user.role.name,
        action=action,
        resource_type="customer",
        resource_id=str(customer.id),
        ip_address=ip_address,
        user_agent=user_agent,
        details={
            "previous_assignee_id": str(previous_assignee) if previous_assignee else None,
            "new_assignee_id": str(assignee.id),
            "reassigned_open_leads": reassigned_leads,
        },
    )
    db.commit()
    db.refresh(customer)
    return customer


def create_lead(
    db: Session,
    *,
    actor_user: User,
    payload: LeadCreateRequest,
    ip_address: str,
    user_agent: str | None,
) -> Lead:
    is_admin = actor_user.role.name == "ADMIN"
    customer = repository.get_customer_for_user(
        db,
        company_id=actor_user.company_id,
        customer_id=payload.customer_id,
        is_admin=is_admin,
        user_id=actor_user.id,
    )
    if customer is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Customer not found."
        )

    project_id = _validate_project_and_unit_for_lead(
        db,
        company_id=actor_user.company_id,
        interested_project_id=payload.interested_project_id,
        interested_unit_id=payload.interested_unit_id,
    )

    assignee_id: uuid.UUID | None = None
    if not is_admin:
        if (
            payload.assigned_to_user_id is not None
            and payload.assigned_to_user_id != actor_user.id
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Salespersons cannot assign leads to other representatives.",
            )
        assignee_id = actor_user.id
    elif payload.assigned_to_user_id is not None:
        assignee = _validate_assignee_in_company(
            db, company_id=actor_user.company_id, user_id=payload.assigned_to_user_id
        )
        assignee_id = assignee.id

    lead = _create_lead_entity(
        db,
        company_id=actor_user.company_id,
        actor_user=actor_user,
        customer_id=customer.id,
        project_id=project_id,
        unit_id=payload.interested_unit_id,
        assignee_id=assignee_id,
        priority=payload.priority,
        next_follow_up_at=payload.next_follow_up_at,
        notes=payload.notes,
        ip_address=ip_address,
        user_agent=user_agent,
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

    # Keep direct customer ownership aligned if customer belonged solely to previous_assignee
    if previous_assignee and lead.customer and lead.customer.assigned_to_user_id == previous_assignee:
        other_lead = db.scalar(
            select(Lead.id)
            .where(
                Lead.company_id == admin_user.company_id,
                Lead.customer_id == lead.customer_id,
                Lead.id != lead.id,
                Lead.assigned_to_user_id == previous_assignee,
            )
            .limit(1)
        )
        if other_lead is None:
            lead.customer.assigned_to_user_id = assignee.id
            lead.customer.assigned_by_user_id = admin_user.id
            lead.customer.assigned_at = utc_now()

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
