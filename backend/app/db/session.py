"""SQLAlchemy 2.x database engine and session management using psycopg."""

from __future__ import annotations

from collections.abc import Generator
from functools import lru_cache

from sqlalchemy import Engine, create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings


def validate_app_database_url(database_url: str) -> str:
    """Ensure DATABASE_URL is configured and does not use the postgres superuser."""
    if not database_url:
        raise RuntimeError(
            "DATABASE_URL is not configured. Configure backend/.env privately before running."
        )
    parsed = make_url(database_url)
    if parsed.username == "postgres":
        raise RuntimeError(
            "Security policy violation: application must not connect as 'postgres' superuser."
        )
    return database_url


@lru_cache
def get_engine() -> Engine:
    """Return a cached SQLAlchemy engine connected via psycopg."""
    settings = get_settings()
    url = validate_app_database_url(settings.database_url)
    return create_engine(
        url,
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=10,
    )


@lru_cache
def get_session_factory() -> sessionmaker[Session]:
    """Return a cached sessionmaker bound to the application engine."""
    return sessionmaker(
        bind=get_engine(),
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a scoped PostgreSQL session."""
    session_factory = get_session_factory()
    db = session_factory()
    try:
        yield db
    finally:
        db.close()
