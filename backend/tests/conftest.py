"""Pytest fixtures providing an isolated PostgreSQL test database (buildguard_ai_test)."""

from __future__ import annotations

from collections.abc import Generator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.core.rate_limit import call_rate_limiter, login_rate_limiter
from app.db.session import get_db
from app.main import app

BACKEND_DIR = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session")
def test_engine():
    """Run Alembic migrations against the separate test database and return engine."""
    settings = get_settings()
    if not settings.test_database_url:
        raise RuntimeError("TEST_DATABASE_URL must be configured in backend/.env.")

    parsed_test = make_url(settings.test_database_url)
    parsed_main = make_url(settings.database_url) if settings.database_url else None

    if parsed_test.username == "postgres":
        raise RuntimeError("Tests must not connect as 'postgres' superuser.")
    if parsed_main and parsed_test.database == parsed_main.database:
        raise RuntimeError("TEST_DATABASE_URL must target a separate test database.")

    alembic_cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    alembic_cfg.attributes["database_url"] = settings.test_database_url
    command.upgrade(alembic_cfg, "head")

    engine = create_engine(settings.test_database_url, pool_pre_ping=True)
    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture()
def db_session_factory(test_engine) -> Generator[sessionmaker[Session], None, None]:
    """Truncate tenant/auth/CRM tables cleanly between tests while preserving seeded roles."""
    factory = sessionmaker(
        bind=test_engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )
    login_rate_limiter.clear_all()
    call_rate_limiter.clear_all()
    with test_engine.begin() as conn:
        conn.execute(
            text(
                "TRUNCATE TABLE "
                "admin_notifications, "
                "unified_ai_reports, "
                "ai_pipeline_stages, "
                "ai_pipeline_runs, "
                "company_ai_preferences, "
                "price_verification_findings, "
                "extracted_monetary_statements, "
                "price_verification_property_matches, "
                "price_verification_results, "
                "property_price_verification_jobs, "
                "conversation_analysis_findings, "
                "conversation_analysis_results, "
                "conversation_analysis_jobs, "
                "transcript_corrections, "
                "speaker_attributed_segments, "
                "speaker_intervals, "
                "detected_speakers, "
                "speaker_diarization_results, "
                "speaker_diarization_jobs, "
                "transcription_segments, "
                "transcription_results, "
                "transcription_jobs, "
                "audio_recordings, "
                "call_recordings, "
                "call_status_events, "
                "business_calls, "
                "telephony_provider_configs, "
                "authorized_office_networks, "
                "bookings, "
                "construction_media, "
                "construction_updates, "
                "construction_milestones, "
                "project_assignments, "
                "lead_activities, "
                "leads, "
                "customers, "
                "property_price_history, "
                "property_units, "
                "project_floors, "
                "project_wings, "
                "projects, "
                "audit_logs, "
                "password_reset_tokens, "
                "account_activation_tokens, "
                "refresh_tokens, "
                "employee_profiles, "
                "users, "
                "companies "
                "RESTART IDENTITY CASCADE"
            )
        )
    yield factory
    login_rate_limiter.clear_all()
    call_rate_limiter.clear_all()


@pytest.fixture()
def db_session(db_session_factory: sessionmaker[Session]) -> Generator[Session, None, None]:
    """Provide a direct SQLAlchemy Session against the test database."""
    session = db_session_factory()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def client(
    db_session_factory: sessionmaker[Session], tmp_path: Path
) -> Generator[TestClient, None, None]:
    """Provide a FastAPI TestClient wired strictly to the isolated test database."""
    base_settings = get_settings()
    test_settings = Settings(
        **{
            **base_settings.model_dump(),
            "local_storage_dir": str(tmp_path / "uploads"),
        }
    )

    def _override_get_db() -> Generator[Session, None, None]:
        db = db_session_factory()
        try:
            yield db
        finally:
            db.close()

    def _override_get_settings() -> Settings:
        return test_settings

    app.dependency_overrides[get_db] = _override_get_db
    app.dependency_overrides[get_settings] = _override_get_settings
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()
