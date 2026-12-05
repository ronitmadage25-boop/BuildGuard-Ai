"""Dashboard and reporting endpoints backed by real PostgreSQL aggregations."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.modules.dashboard import service
from app.modules.dashboard.schemas import (
    AdminDashboardSummaryResponse,
    SalespersonStatsSummary,
)
from app.modules.identity.dependencies import get_current_active_user, require_admin
from app.modules.identity.models import User

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/summary", response_model=AdminDashboardSummaryResponse)
def get_admin_summary(
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> AdminDashboardSummaryResponse:
    """Return company-wide real-time CRM, inventory, construction, and booking summary."""
    return service.get_admin_dashboard_summary(db, company_id=admin_user.company_id)


@router.get("/salesperson", response_model=SalespersonStatsSummary)
def get_salesperson_summary(
    salesperson_id: uuid.UUID | None = Query(default=None),
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> SalespersonStatsSummary:
    """Return salesperson-specific lead, follow-up, and booking statistics."""
    is_admin = current_user.role.name == "ADMIN"
    if salesperson_id is not None and not is_admin and salesperson_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Salespersons can only view their own dashboard statistics.",
        )

    target_id = salesperson_id if (is_admin and salesperson_id is not None) else current_user.id
    stats = service.get_salesperson_stats(
        db, company_id=current_user.company_id, salesperson_id=target_id
    )
    if stats is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Salesperson not found."
        )
    return stats
