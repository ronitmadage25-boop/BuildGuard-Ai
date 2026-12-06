"""Company-scoped read-only audit log feed for administrator dashboards."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.modules.audit.models import AuditLog
from app.modules.identity.dependencies import require_admin
from app.modules.identity.models import User

router = APIRouter(prefix="/audit-logs", tags=["audit"])


class AuditLogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    company_id: uuid.UUID | None
    actor_user_id: uuid.UUID | None
    actor_role: str | None
    action: str
    resource_type: str
    resource_id: str | None
    details: dict[str, Any] | None
    created_at: datetime


class PaginatedAuditLogsResponse(BaseModel):
    items: list[AuditLogResponse]
    total: int
    page: int
    page_size: int


@router.get("", response_model=PaginatedAuditLogsResponse)
def list_audit_logs(
    resource_type: str | None = Query(default=None),
    action: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=50),
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> PaginatedAuditLogsResponse:
    """Return company-isolated, sanitized audit events ordered most recent first."""
    filters = [AuditLog.company_id == admin_user.company_id]
    if resource_type:
        filters.append(AuditLog.resource_type == resource_type)
    if action:
        filters.append(AuditLog.action == action)

    total = db.scalar(select(func.count(AuditLog.id)).where(*filters)) or 0
    rows = list(
        db.scalars(
            select(AuditLog)
            .where(*filters)
            .order_by(AuditLog.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
    )
    return PaginatedAuditLogsResponse(
        items=[AuditLogResponse.model_validate(row) for row in rows],
        total=int(total),
        page=page,
        page_size=page_size,
    )
