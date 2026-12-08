"""Business services for project hierarchy, inventory, and immutable pricing."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from decimal import Decimal

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.modules.audit.service import record_audit_log
from app.modules.construction.models import ProjectAssignment
from app.modules.identity.models import Role, User
from app.modules.inventory import repository
from app.modules.inventory.models import (
    Project,
    ProjectFloor,
    ProjectWing,
    PropertyPriceHistory,
    PropertyUnit,
)
from app.modules.inventory.schemas import (
    FloorCreateRequest,
    ProjectCreateRequest,
    ProjectUpdateRequest,
    PropertyPriceUpdateRequest,
    PropertyUnitCreateRequest,
    PropertyUnitUpdateRequest,
    WingCreateRequest,
)


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _ensure_project_visible_to_user(project: Project | None, user: User) -> Project:
    if project is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found.",
        )
    if user.role.name != "ADMIN" and (not project.is_published or project.is_archived):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found.",
        )
    return project


def _ensure_unit_visible_to_user(
    db: Session, *, unit: PropertyUnit | None, user: User
) -> PropertyUnit:
    if unit is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Property unit not found.",
        )
    if user.role.name != "ADMIN":
        project = repository.get_project_in_company(
            db, company_id=user.company_id, project_id=unit.project_id
        )
        if (
            not unit.is_published
            or project is None
            or not project.is_published
            or project.is_archived
        ):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Property unit not found.",
            )
    return unit


def create_project(
    db: Session,
    *,
    admin_user: User,
    payload: ProjectCreateRequest,
    ip_address: str,
    user_agent: str | None,
) -> Project:
    project = Project(
        company_id=admin_user.company_id,
        name=payload.name.strip(),
        code=payload.code.strip().upper(),
        description=payload.description.strip() if payload.description else None,
        address=payload.address.strip(),
        city=payload.city.strip(),
        state=payload.state.strip(),
        pin_code=payload.pin_code.strip(),
        rera_number=payload.rera_number.strip() if payload.rera_number else None,
        project_type=payload.project_type.strip().upper(),
        start_date=payload.start_date,
        expected_completion_date=payload.expected_completion_date,
        status=payload.status,
        construction_progress_percent=payload.construction_progress_percent,
        is_published=payload.is_published,
        created_by_user_id=admin_user.id,
    )
    db.add(project)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A project with this code already exists in your company.",
        ) from exc

    record_audit_log(
        db,
        company_id=admin_user.company_id,
        actor_user_id=admin_user.id,
        actor_role=admin_user.role.name,
        action="PROJECT_CREATED",
        resource_type="project",
        resource_id=str(project.id),
        ip_address=ip_address,
        user_agent=user_agent,
        details={"code": project.code, "is_published": project.is_published},
    )
    db.commit()
    db.refresh(project)
    return project


def get_project_detail(
    db: Session, *, current_user: User, project_id: uuid.UUID
) -> Project:
    project = repository.get_project_in_company(
        db, company_id=current_user.company_id, project_id=project_id
    )
    return _ensure_project_visible_to_user(project, current_user)


def update_project(
    db: Session,
    *,
    admin_user: User,
    project_id: uuid.UUID,
    payload: ProjectUpdateRequest,
    ip_address: str,
    user_agent: str | None,
) -> Project:
    project = repository.get_project_in_company(
        db, company_id=admin_user.company_id, project_id=project_id
    )
    if project is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Project not found."
        )

    updates = payload.model_dump(exclude_unset=True)
    new_start = updates.get("start_date", project.start_date)
    new_end = updates.get("expected_completion_date", project.expected_completion_date)
    if new_start and new_end and new_end < new_start:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="expected_completion_date cannot be earlier than start_date.",
        )

    for key, val in updates.items():
        if isinstance(val, str):
            val = val.strip().upper() if key == "project_type" else val.strip()
        setattr(project, key, val)

    record_audit_log(
        db,
        company_id=admin_user.company_id,
        actor_user_id=admin_user.id,
        actor_role=admin_user.role.name,
        action="PROJECT_UPDATED",
        resource_type="project",
        resource_id=str(project.id),
        ip_address=ip_address,
        user_agent=user_agent,
        details={"updated_fields": sorted(updates.keys())},
    )
    db.commit()
    db.refresh(project)
    return project


def archive_project(
    db: Session,
    *,
    admin_user: User,
    project_id: uuid.UUID,
    ip_address: str,
    user_agent: str | None,
) -> Project:
    project = repository.get_project_in_company(
        db, company_id=admin_user.company_id, project_id=project_id
    )
    if project is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Project not found."
        )
    project.is_archived = True
    project.is_published = False
    project.archived_at = utc_now()

    record_audit_log(
        db,
        company_id=admin_user.company_id,
        actor_user_id=admin_user.id,
        actor_role=admin_user.role.name,
        action="PROJECT_ARCHIVED",
        resource_type="project",
        resource_id=str(project.id),
        ip_address=ip_address,
        user_agent=user_agent,
    )
    db.commit()
    db.refresh(project)
    return project


def create_wing(
    db: Session,
    *,
    admin_user: User,
    project_id: uuid.UUID,
    payload: WingCreateRequest,
    ip_address: str,
    user_agent: str | None,
) -> ProjectWing:
    project = repository.get_project_in_company(
        db, company_id=admin_user.company_id, project_id=project_id
    )
    if project is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Project not found."
        )

    wing = ProjectWing(
        company_id=admin_user.company_id,
        project_id=project.id,
        name=payload.name.strip(),
        code=payload.code.strip().upper(),
        total_floors=payload.total_floors,
        construction_progress_percent=payload.construction_progress_percent,
    )
    db.add(wing)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A wing with this code already exists in the project.",
        ) from exc

    record_audit_log(
        db,
        company_id=admin_user.company_id,
        actor_user_id=admin_user.id,
        actor_role=admin_user.role.name,
        action="PROJECT_WING_CREATED",
        resource_type="project_wing",
        resource_id=str(wing.id),
        ip_address=ip_address,
        user_agent=user_agent,
        details={"project_id": str(project.id), "code": wing.code},
    )
    db.commit()
    db.refresh(wing)
    return wing


def list_wings(
    db: Session, *, current_user: User, project_id: uuid.UUID
) -> list[ProjectWing]:
    project = get_project_detail(
        db, current_user=current_user, project_id=project_id
    )
    return list(
        db.scalars(
            select(ProjectWing)
            .where(
                ProjectWing.company_id == current_user.company_id,
                ProjectWing.project_id == project.id,
            )
            .order_by(ProjectWing.code.asc())
        ).all()
    )


def create_floor(
    db: Session,
    *,
    admin_user: User,
    project_id: uuid.UUID,
    wing_id: uuid.UUID,
    payload: FloorCreateRequest,
    ip_address: str,
    user_agent: str | None,
) -> ProjectFloor:
    wing = repository.get_wing_in_project(
        db,
        company_id=admin_user.company_id,
        project_id=project_id,
        wing_id=wing_id,
    )
    if wing is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Project wing not found."
        )

    floor = ProjectFloor(
        company_id=admin_user.company_id,
        project_id=project_id,
        wing_id=wing.id,
        floor_number=payload.floor_number,
        label=payload.label.strip(),
    )
    db.add(floor)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This floor number already exists in the wing.",
        ) from exc

    record_audit_log(
        db,
        company_id=admin_user.company_id,
        actor_user_id=admin_user.id,
        actor_role=admin_user.role.name,
        action="PROJECT_FLOOR_CREATED",
        resource_type="project_floor",
        resource_id=str(floor.id),
        ip_address=ip_address,
        user_agent=user_agent,
        details={"wing_id": str(wing.id), "floor_number": floor.floor_number},
    )
    db.commit()
    db.refresh(floor)
    return floor


def list_floors(
    db: Session,
    *,
    current_user: User,
    project_id: uuid.UUID,
    wing_id: uuid.UUID,
) -> list[ProjectFloor]:
    project = get_project_detail(
        db, current_user=current_user, project_id=project_id
    )
    wing = repository.get_wing_in_project(
        db,
        company_id=current_user.company_id,
        project_id=project.id,
        wing_id=wing_id,
    )
    if wing is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Project wing not found."
        )
    return list(
        db.scalars(
            select(ProjectFloor)
            .where(
                ProjectFloor.company_id == current_user.company_id,
                ProjectFloor.wing_id == wing.id,
            )
            .order_by(ProjectFloor.floor_number.asc())
        ).all()
    )


def assign_salesperson_to_project(
    db: Session,
    *,
    admin_user: User,
    project_id: uuid.UUID,
    target_user_id: uuid.UUID,
    ip_address: str,
    user_agent: str | None,
) -> ProjectAssignment:
    project = repository.get_project_in_company(
        db, company_id=admin_user.company_id, project_id=project_id
    )
    if project is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Project not found."
        )

    target_user = db.scalar(
        select(User)
        .join(Role, Role.id == User.role_id)
        .where(
            User.id == target_user_id,
            User.company_id == admin_user.company_id,
        )
    )
    if target_user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Employee not found in your company.",
        )

    assignment = ProjectAssignment(
        company_id=admin_user.company_id,
        project_id=project.id,
        user_id=target_user.id,
        assigned_by_user_id=admin_user.id,
    )
    db.add(assignment)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="User is already assigned to this project.",
        ) from exc

    record_audit_log(
        db,
        company_id=admin_user.company_id,
        actor_user_id=admin_user.id,
        actor_role=admin_user.role.name,
        action="PROJECT_SALESPERSON_ASSIGNED",
        resource_type="project_assignment",
        resource_id=str(assignment.id),
        ip_address=ip_address,
        user_agent=user_agent,
        details={"project_id": str(project.id), "user_id": str(target_user.id)},
    )
    db.commit()
    db.refresh(assignment)
    return assignment


def list_project_assignments(
    db: Session, *, admin_user: User, project_id: uuid.UUID
) -> list[ProjectAssignment]:
    project = repository.get_project_in_company(
        db, company_id=admin_user.company_id, project_id=project_id
    )
    if project is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Project not found."
        )
    return list(
        db.scalars(
            select(ProjectAssignment).where(
                ProjectAssignment.company_id == admin_user.company_id,
                ProjectAssignment.project_id == project.id,
            )
        ).all()
    )


def remove_salesperson_from_project(
    db: Session,
    *,
    admin_user: User,
    project_id: uuid.UUID,
    target_user_id: uuid.UUID,
    ip_address: str,
    user_agent: str | None,
) -> None:
    """Remove a salesperson assignment from a company project with audit logging."""
    project = repository.get_project_in_company(
        db, company_id=admin_user.company_id, project_id=project_id
    )
    if project is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Project not found."
        )

    assignment = db.scalar(
        select(ProjectAssignment).where(
            ProjectAssignment.company_id == admin_user.company_id,
            ProjectAssignment.project_id == project.id,
            ProjectAssignment.user_id == target_user_id,
        )
    )
    if assignment is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project assignment not found.",
        )

    assignment_id = str(assignment.id)
    db.delete(assignment)
    record_audit_log(
        db,
        company_id=admin_user.company_id,
        actor_user_id=admin_user.id,
        actor_role=admin_user.role.name,
        action="PROJECT_SALESPERSON_UNASSIGNED",
        resource_type="project_assignment",
        resource_id=assignment_id,
        ip_address=ip_address,
        user_agent=user_agent,
        details={"project_id": str(project.id), "user_id": str(target_user_id)},
    )
    db.commit()


def _compute_total_price(
    base: Decimal, charges: Decimal, taxes: Decimal
) -> Decimal:
    return (base + charges + taxes).quantize(Decimal("0.01"))


def create_property_unit(
    db: Session,
    *,
    admin_user: User,
    payload: PropertyUnitCreateRequest,
    ip_address: str,
    user_agent: str | None,
) -> PropertyUnit:
    project = repository.get_project_in_company(
        db, company_id=admin_user.company_id, project_id=payload.project_id
    )
    if project is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Project not found."
        )

    wing = repository.get_wing_in_project(
        db,
        company_id=admin_user.company_id,
        project_id=payload.project_id,
        wing_id=payload.wing_id,
    )
    if wing is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Project wing not found."
        )

    floor = repository.get_floor_in_wing(
        db,
        company_id=admin_user.company_id,
        project_id=payload.project_id,
        wing_id=payload.wing_id,
        floor_id=payload.floor_id,
    )
    if floor is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Project floor not found."
        )

    total_price = _compute_total_price(
        payload.approved_base_price,
        payload.additional_charges,
        payload.applicable_taxes,
    )

    unit = PropertyUnit(
        company_id=admin_user.company_id,
        project_id=project.id,
        wing_id=wing.id,
        floor_id=floor.id,
        unit_number=payload.unit_number.strip().upper(),
        property_type=payload.property_type.strip().upper(),
        carpet_area_sqft=payload.carpet_area_sqft.quantize(Decimal("0.01")),
        built_up_area_sqft=(
            payload.built_up_area_sqft.quantize(Decimal("0.01"))
            if payload.built_up_area_sqft is not None
            else None
        ),
        facing=payload.facing.strip() if payload.facing else None,
        description=payload.description.strip() if payload.description else None,
        approved_base_price=payload.approved_base_price,
        additional_charges=payload.additional_charges,
        applicable_taxes=payload.applicable_taxes,
        approved_total_price=total_price,
        pricing_version=1,
        availability_status="AVAILABLE",
        construction_status=payload.construction_status,
        is_published=payload.is_published,
    )
    db.add(unit)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A property unit with this number already exists on this floor.",
        ) from exc

    history = PropertyPriceHistory(
        company_id=admin_user.company_id,
        property_unit_id=unit.id,
        pricing_version=1,
        old_base_price=None,
        new_base_price=unit.approved_base_price,
        old_additional_charges=None,
        new_additional_charges=unit.additional_charges,
        old_applicable_taxes=None,
        new_applicable_taxes=unit.applicable_taxes,
        old_total_price=None,
        new_total_price=unit.approved_total_price,
        change_reason=payload.price_reason.strip(),
        changed_by_user_id=admin_user.id,
    )
    db.add(history)

    record_audit_log(
        db,
        company_id=admin_user.company_id,
        actor_user_id=admin_user.id,
        actor_role=admin_user.role.name,
        action="PROPERTY_UNIT_CREATED",
        resource_type="property_unit",
        resource_id=str(unit.id),
        ip_address=ip_address,
        user_agent=user_agent,
        details={
            "unit_number": unit.unit_number,
            "approved_total_price": str(unit.approved_total_price),
        },
    )
    db.commit()
    db.refresh(unit)
    return unit


def get_property_detail(
    db: Session, *, current_user: User, unit_id: uuid.UUID
) -> PropertyUnit:
    unit = repository.get_unit_in_company(
        db, company_id=current_user.company_id, unit_id=unit_id
    )
    return _ensure_unit_visible_to_user(db, unit=unit, user=current_user)


def update_property_metadata(
    db: Session,
    *,
    admin_user: User,
    unit_id: uuid.UUID,
    payload: PropertyUnitUpdateRequest,
    ip_address: str,
    user_agent: str | None,
) -> PropertyUnit:
    unit = repository.get_unit_in_company(
        db, company_id=admin_user.company_id, unit_id=unit_id, for_update=True
    )
    if unit is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Property unit not found."
        )

    updates = payload.model_dump(exclude_unset=True)
    if "availability_status" in updates and unit.availability_status in (
        "RESERVED",
        "BOOKED",
        "SOLD",
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Cannot manually change availability while unit is "
                f"{unit.availability_status}."
            ),
        )

    new_carpet = updates.get("carpet_area_sqft", unit.carpet_area_sqft)
    new_built_up = updates.get("built_up_area_sqft", unit.built_up_area_sqft)
    if new_built_up is not None and new_built_up < new_carpet:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="built_up_area_sqft must be >= carpet_area_sqft.",
        )

    previous_availability = unit.availability_status
    for key, val in updates.items():
        if key == "property_type" and isinstance(val, str):
            val = val.strip().upper()
        elif isinstance(val, str) and key in ("facing", "description"):
            val = val.strip()
        setattr(unit, key, val)

    action = (
        "PROPERTY_STATUS_CHANGED"
        if "availability_status" in updates
        and updates["availability_status"] != previous_availability
        else "PROPERTY_UPDATED"
    )
    record_audit_log(
        db,
        company_id=admin_user.company_id,
        actor_user_id=admin_user.id,
        actor_role=admin_user.role.name,
        action=action,
        resource_type="property_unit",
        resource_id=str(unit.id),
        ip_address=ip_address,
        user_agent=user_agent,
        details={"updated_fields": sorted(updates.keys())},
    )
    db.commit()
    db.refresh(unit)
    return unit


def update_property_price(
    db: Session,
    *,
    admin_user: User,
    unit_id: uuid.UUID,
    payload: PropertyPriceUpdateRequest,
    ip_address: str,
    user_agent: str | None,
) -> PropertyUnit:
    unit = repository.get_unit_in_company(
        db, company_id=admin_user.company_id, unit_id=unit_id, for_update=True
    )
    if unit is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Property unit not found."
        )

    old_base = unit.approved_base_price
    old_charges = unit.additional_charges
    old_taxes = unit.applicable_taxes
    old_total = unit.approved_total_price

    new_total = _compute_total_price(
        payload.approved_base_price,
        payload.additional_charges,
        payload.applicable_taxes,
    )

    unit.approved_base_price = payload.approved_base_price
    unit.additional_charges = payload.additional_charges
    unit.applicable_taxes = payload.applicable_taxes
    unit.approved_total_price = new_total
    unit.pricing_version += 1

    history = PropertyPriceHistory(
        company_id=admin_user.company_id,
        property_unit_id=unit.id,
        pricing_version=unit.pricing_version,
        old_base_price=old_base,
        new_base_price=unit.approved_base_price,
        old_additional_charges=old_charges,
        new_additional_charges=unit.additional_charges,
        old_applicable_taxes=old_taxes,
        new_applicable_taxes=unit.applicable_taxes,
        old_total_price=old_total,
        new_total_price=unit.approved_total_price,
        change_reason=payload.reason.strip(),
        changed_by_user_id=admin_user.id,
    )
    db.add(history)

    from app.modules.transcription.price_verification_service import (
        mark_price_verifications_stale_for_unit,
    )

    mark_price_verifications_stale_for_unit(
        db,
        unit_id=unit.id,
        company_id=admin_user.company_id,
        reason=f"Approved pricing updated to version v{unit.pricing_version}; re-run price verification.",
    )

    record_audit_log(
        db,
        company_id=admin_user.company_id,
        actor_user_id=admin_user.id,
        actor_role=admin_user.role.name,
        action="PROPERTY_PRICE_CHANGED",
        resource_type="property_unit",
        resource_id=str(unit.id),
        ip_address=ip_address,
        user_agent=user_agent,
        details={
            "pricing_version": unit.pricing_version,
            "old_total_price": str(old_total),
            "new_total_price": str(unit.approved_total_price),
            "reason": payload.reason.strip(),
        },
    )
    db.commit()
    db.refresh(unit)
    return unit


def mark_property_sold(
    db: Session,
    *,
    admin_user: User,
    unit_id: uuid.UUID,
    ip_address: str,
    user_agent: str | None,
) -> PropertyUnit:
    unit = repository.get_unit_in_company(
        db, company_id=admin_user.company_id, unit_id=unit_id, for_update=True
    )
    if unit is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Property unit not found."
        )
    if unit.availability_status != "BOOKED":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only BOOKED properties can be marked SOLD by an administrator.",
        )

    unit.availability_status = "SOLD"
    record_audit_log(
        db,
        company_id=admin_user.company_id,
        actor_user_id=admin_user.id,
        actor_role=admin_user.role.name,
        action="PROPERTY_MARKED_SOLD",
        resource_type="property_unit",
        resource_id=str(unit.id),
        ip_address=ip_address,
        user_agent=user_agent,
        details={"previous_status": "BOOKED", "new_status": "SOLD"},
    )
    db.commit()
    db.refresh(unit)
    return unit
