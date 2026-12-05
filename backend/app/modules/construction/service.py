"""Services for construction milestones, approval-gated progress updates, and secure media."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

from fastapi import HTTPException, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.core.config import Settings
from app.core.storage import get_storage_backend, validate_and_sniff_image
from app.modules.audit.service import record_audit_log
from app.modules.construction.models import (
    ConstructionMedia,
    ConstructionMilestone,
    ConstructionUpdate,
    ProjectAssignment,
)
from app.modules.construction.schemas import (
    ConstructionUpdateCreateRequest,
    ConstructionUpdateReviewRequest,
    MilestoneCreateRequest,
    MilestoneUpdateRequest,
)
from app.modules.identity.models import User
from app.modules.inventory.repository import (
    get_project_in_company,
    get_wing_in_project,
)


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _is_salesperson_assigned_to_project(
    db: Session, *, company_id: uuid.UUID, project_id: uuid.UUID, user_id: uuid.UUID
) -> bool:
    return (
        db.scalar(
            select(ProjectAssignment.id).where(
                ProjectAssignment.company_id == company_id,
                ProjectAssignment.project_id == project_id,
                ProjectAssignment.user_id == user_id,
            )
        )
        is not None
    )


def create_milestone(
    db: Session,
    *,
    admin_user: User,
    payload: MilestoneCreateRequest,
    ip_address: str,
    user_agent: str | None,
) -> ConstructionMilestone:
    project = get_project_in_company(
        db, company_id=admin_user.company_id, project_id=payload.project_id
    )
    if project is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Project not found."
        )

    if payload.wing_id is not None:
        wing = get_wing_in_project(
            db,
            company_id=admin_user.company_id,
            project_id=project.id,
            wing_id=payload.wing_id,
        )
        if wing is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Project wing not found."
            )

    milestone = ConstructionMilestone(
        company_id=admin_user.company_id,
        project_id=project.id,
        wing_id=payload.wing_id,
        name=payload.name.strip(),
        description=payload.description.strip() if payload.description else None,
        target_date=payload.target_date,
        completion_percent=payload.completion_percent.quantize(Decimal("0.01")),
        status=payload.status,
        sort_order=payload.sort_order,
        created_by_user_id=admin_user.id,
    )
    db.add(milestone)
    db.flush()

    record_audit_log(
        db,
        company_id=admin_user.company_id,
        actor_user_id=admin_user.id,
        actor_role=admin_user.role.name,
        action="CONSTRUCTION_MILESTONE_CREATED",
        resource_type="construction_milestone",
        resource_id=str(milestone.id),
        ip_address=ip_address,
        user_agent=user_agent,
    )
    db.commit()
    db.refresh(milestone)
    return milestone


def update_milestone(
    db: Session,
    *,
    admin_user: User,
    milestone_id: uuid.UUID,
    payload: MilestoneUpdateRequest,
    ip_address: str,
    user_agent: str | None,
) -> ConstructionMilestone:
    milestone = db.scalar(
        select(ConstructionMilestone).where(
            ConstructionMilestone.id == milestone_id,
            ConstructionMilestone.company_id == admin_user.company_id,
        )
    )
    if milestone is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Milestone not found."
        )

    updates = payload.model_dump(exclude_unset=True)
    for key, val in updates.items():
        if key == "completion_percent" and val is not None:
            val = val.quantize(Decimal("0.01"))
        elif isinstance(val, str) and key in ("name", "description"):
            val = val.strip()
        setattr(milestone, key, val)

    record_audit_log(
        db,
        company_id=admin_user.company_id,
        actor_user_id=admin_user.id,
        actor_role=admin_user.role.name,
        action="CONSTRUCTION_MILESTONE_UPDATED",
        resource_type="construction_milestone",
        resource_id=str(milestone.id),
        ip_address=ip_address,
        user_agent=user_agent,
        details={"updated_fields": sorted(updates.keys())},
    )
    db.commit()
    db.refresh(milestone)
    return milestone


def list_milestones(
    db: Session,
    *,
    current_user: User,
    project_id: uuid.UUID,
    wing_id: uuid.UUID | None = None,
) -> list[ConstructionMilestone]:
    project = get_project_in_company(
        db, company_id=current_user.company_id, project_id=project_id
    )
    if project is None or (
        current_user.role.name != "ADMIN"
        and (not project.is_published or project.is_archived)
    ):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Project not found."
        )

    stmt = select(ConstructionMilestone).where(
        ConstructionMilestone.company_id == current_user.company_id,
        ConstructionMilestone.project_id == project.id,
    )
    if wing_id is not None:
        stmt = stmt.where(ConstructionMilestone.wing_id == wing_id)
    return list(db.scalars(stmt.order_by(ConstructionMilestone.sort_order.asc())).all())


def create_construction_update(
    db: Session,
    *,
    current_user: User,
    payload: ConstructionUpdateCreateRequest,
    ip_address: str,
    user_agent: str | None,
) -> ConstructionUpdate:
    is_admin = current_user.role.name == "ADMIN"
    project = get_project_in_company(
        db, company_id=current_user.company_id, project_id=payload.project_id
    )
    if project is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Project not found."
        )

    if not is_admin:
        if not project.is_published or project.is_archived:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Project not found."
            )
        if not _is_salesperson_assigned_to_project(
            db,
            company_id=current_user.company_id,
            project_id=project.id,
            user_id=current_user.id,
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Salespersons can only submit construction updates for assigned projects.",
            )
        if payload.publish_immediately:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Salespersons cannot publish unapproved construction progress.",
            )

    wing = None
    if payload.wing_id is not None:
        wing = get_wing_in_project(
            db,
            company_id=current_user.company_id,
            project_id=project.id,
            wing_id=payload.wing_id,
        )
        if wing is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Project wing not found."
            )

    if payload.milestone_id is not None:
        milestone = db.scalar(
            select(ConstructionMilestone).where(
                ConstructionMilestone.id == payload.milestone_id,
                ConstructionMilestone.company_id == current_user.company_id,
                ConstructionMilestone.project_id == project.id,
            )
        )
        if milestone is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Construction milestone not found.",
            )

    now = utc_now()
    progress_val = payload.progress_percent.quantize(Decimal("0.01"))
    auto_approve = is_admin and payload.publish_immediately

    update_row = ConstructionUpdate(
        company_id=current_user.company_id,
        project_id=project.id,
        wing_id=payload.wing_id,
        milestone_id=payload.milestone_id,
        title=payload.title.strip(),
        description=payload.description.strip(),
        update_date=payload.update_date,
        progress_percent=progress_val,
        submitted_by_user_id=current_user.id,
        approval_status="APPROVED" if auto_approve else "PENDING_APPROVAL",
        is_published=auto_approve,
        reviewed_by_user_id=current_user.id if auto_approve else None,
        reviewed_at=now if auto_approve else None,
    )
    db.add(update_row)
    db.flush()

    if auto_approve:
        if wing is not None:
            wing.construction_progress_percent = progress_val
        else:
            project.construction_progress_percent = progress_val

    record_audit_log(
        db,
        company_id=current_user.company_id,
        actor_user_id=current_user.id,
        actor_role=current_user.role.name,
        action="CONSTRUCTION_UPDATE_SUBMITTED",
        resource_type="construction_update",
        resource_id=str(update_row.id),
        ip_address=ip_address,
        user_agent=user_agent,
        details={
            "project_id": str(project.id),
            "progress_percent": str(progress_val),
            "approval_status": update_row.approval_status,
        },
    )
    db.commit()
    db.refresh(update_row)
    return update_row


def review_construction_update(
    db: Session,
    *,
    admin_user: User,
    update_id: uuid.UUID,
    approve: bool,
    payload: ConstructionUpdateReviewRequest,
    ip_address: str,
    user_agent: str | None,
) -> ConstructionUpdate:
    update_row = db.scalar(
        select(ConstructionUpdate)
        .options(selectinload(ConstructionUpdate.media_items))
        .where(
            ConstructionUpdate.id == update_id,
            ConstructionUpdate.company_id == admin_user.company_id,
        )
        .with_for_update(of=ConstructionUpdate)
    )
    if update_row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Construction update not found.",
        )

    now = utc_now()
    update_row.reviewed_by_user_id = admin_user.id
    update_row.reviewed_at = now
    update_row.review_notes = (
        payload.review_notes.strip() if payload.review_notes else None
    )

    if approve:
        update_row.approval_status = "APPROVED"
        update_row.is_published = payload.publish
        if payload.publish:
            project = get_project_in_company(
                db,
                company_id=admin_user.company_id,
                project_id=update_row.project_id,
            )
            if update_row.wing_id is not None:
                wing = get_wing_in_project(
                    db,
                    company_id=admin_user.company_id,
                    project_id=update_row.project_id,
                    wing_id=update_row.wing_id,
                )
                if wing is not None:
                    wing.construction_progress_percent = update_row.progress_percent
            elif project is not None:
                project.construction_progress_percent = update_row.progress_percent
        action = "CONSTRUCTION_UPDATE_APPROVED"
    else:
        update_row.approval_status = "REJECTED"
        update_row.is_published = False
        action = "CONSTRUCTION_UPDATE_REJECTED"

    record_audit_log(
        db,
        company_id=admin_user.company_id,
        actor_user_id=admin_user.id,
        actor_role=admin_user.role.name,
        action=action,
        resource_type="construction_update",
        resource_id=str(update_row.id),
        ip_address=ip_address,
        user_agent=user_agent,
        details={"is_published": update_row.is_published},
    )
    db.commit()
    db.refresh(update_row)
    return update_row


def list_construction_updates(
    db: Session,
    *,
    current_user: User,
    project_id: uuid.UUID | None = None,
    wing_id: uuid.UUID | None = None,
    approval_status: str | None = None,
) -> list[ConstructionUpdate]:
    is_admin = current_user.role.name == "ADMIN"
    stmt = (
        select(ConstructionUpdate)
        .options(joinedload(ConstructionUpdate.media_items))
        .where(ConstructionUpdate.company_id == current_user.company_id)
    )
    if project_id is not None:
        stmt = stmt.where(ConstructionUpdate.project_id == project_id)
    if wing_id is not None:
        stmt = stmt.where(ConstructionUpdate.wing_id == wing_id)
    if approval_status is not None and is_admin:
        stmt = stmt.where(ConstructionUpdate.approval_status == approval_status)
    if not is_admin:
        stmt = stmt.where(
            or_(
                ConstructionUpdate.is_published.is_(True),
                ConstructionUpdate.submitted_by_user_id == current_user.id,
            )
        )
    return list(
        db.scalars(
            stmt.order_by(
                ConstructionUpdate.update_date.desc(),
                ConstructionUpdate.created_at.desc(),
            )
        )
        .unique()
        .all()
    )


def upload_construction_media(
    db: Session,
    *,
    current_user: User,
    update_id: uuid.UUID,
    original_filename: str,
    declared_mime: str | None,
    content: bytes,
    settings: Settings,
    ip_address: str,
    user_agent: str | None,
) -> ConstructionMedia:
    is_admin = current_user.role.name == "ADMIN"
    update_row = db.scalar(
        select(ConstructionUpdate).where(
            ConstructionUpdate.id == update_id,
            ConstructionUpdate.company_id == current_user.company_id,
        )
    )
    if update_row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Construction update not found.",
        )

    if not is_admin:
        if update_row.submitted_by_user_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Cannot upload media to another employee's update.",
            )
        if update_row.approval_status != "PENDING_APPROVAL":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cannot modify media after update review.",
            )

    detected_mime, ext, size_bytes, checksum = validate_and_sniff_image(
        content=content,
        declared_mime=declared_mime,
        settings=settings,
    )
    storage = get_storage_backend(settings)
    object_key = storage.save_bytes(
        company_id=current_user.company_id,
        category="construction",
        extension=ext,
        content=content,
    )

    safe_display_name = Path(original_filename or f"upload.{ext}").name[:255]
    media = ConstructionMedia(
        company_id=current_user.company_id,
        construction_update_id=update_row.id,
        uploaded_by_user_id=current_user.id,
        storage_backend=storage.backend_name,
        object_key=object_key,
        original_filename=safe_display_name,
        mime_type=detected_mime,
        size_bytes=size_bytes,
        sha256_checksum=checksum,
    )
    db.add(media)
    try:
        db.flush()
    except Exception:
        storage.delete_object(object_key)
        raise

    record_audit_log(
        db,
        company_id=current_user.company_id,
        actor_user_id=current_user.id,
        actor_role=current_user.role.name,
        action="CONSTRUCTION_MEDIA_UPLOADED",
        resource_type="construction_media",
        resource_id=str(media.id),
        ip_address=ip_address,
        user_agent=user_agent,
        details={"mime_type": detected_mime, "size_bytes": size_bytes},
    )
    db.commit()
    db.refresh(media)
    return media


def load_authorized_construction_media(
    db: Session,
    *,
    current_user: User,
    media_id: uuid.UUID,
    settings: Settings,
) -> tuple[ConstructionMedia, bytes]:
    media = db.scalar(
        select(ConstructionMedia).where(
            ConstructionMedia.id == media_id,
            ConstructionMedia.company_id == current_user.company_id,
        )
    )
    if media is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Media file not found."
        )

    if current_user.role.name != "ADMIN":
        update_row = db.scalar(
            select(ConstructionUpdate).where(
                ConstructionUpdate.id == media.construction_update_id,
                ConstructionUpdate.company_id == current_user.company_id,
            )
        )
        if update_row is None or (
            not update_row.is_published
            and update_row.submitted_by_user_id != current_user.id
        ):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Media file not found."
            )

    storage = get_storage_backend(settings)
    try:
        data = storage.read_bytes(media.object_key)
    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Stored file missing."
        ) from exc
    return media, data
