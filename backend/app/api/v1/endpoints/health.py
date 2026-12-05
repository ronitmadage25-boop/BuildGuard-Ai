from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_db

router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    """Health check response payload."""

    status: str
    service: str


class ReadinessResponse(BaseModel):
    """Database readiness check response payload."""

    status: str
    service: str
    database: str


@router.get("/health", response_model=HealthResponse)
def get_health() -> HealthResponse:
    """Return service liveness status for environment verification."""
    settings = get_settings()
    return HealthResponse(status="ok", service=settings.app_name)


@router.get("/health/ready", response_model=ReadinessResponse)
def get_readiness(db: Session = Depends(get_db)) -> ReadinessResponse:
    """Verify live PostgreSQL database connectivity."""
    settings = get_settings()
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database connection is unavailable.",
        ) from exc
    return ReadinessResponse(
        status="ready",
        service=settings.app_name,
        database="connected",
    )
