"""Verify PostgreSQL connectivity for buildguard_app using private backend/.env.

Never prints database URLs, passwords, or secrets.
"""

from __future__ import annotations

from pathlib import Path
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from pydantic_settings import BaseSettings, SettingsConfigDict


class DbCheckSettings(BaseSettings):
    database_url: str
    test_database_url: str

    model_config = SettingsConfigDict(
        env_file=str(Path(__file__).resolve().parents[1] / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )


def _check_dsn(label: str, raw_url: str, expected_db: str) -> None:
    parsed = make_url(raw_url)
    if parsed.username == "postgres":
        raise SystemExit(
            f"ERROR: {label} must not use the 'postgres' superuser. Use 'buildguard_app'."
        )
    if parsed.username != "buildguard_app":
        raise SystemExit(
            f"ERROR: {label} username must be 'buildguard_app', found '{parsed.username}'."
        )
    if parsed.database != expected_db:
        raise SystemExit(
            f"ERROR: {label} database must be '{expected_db}', found '{parsed.database}'."
        )

    engine = create_engine(raw_url, pool_pre_ping=True)
    try:
        with engine.connect() as conn:
            row = conn.execute(
                text("SELECT current_user, current_database(), version()")
            ).fetchone()
            print(f"{label}: connected as role={row[0]} db={row[1]} (PostgreSQL verified)")
    finally:
        engine.dispose()


def main() -> None:
    env_file = Path(__file__).resolve().parents[1] / ".env"
    if not env_file.exists():
        raise SystemExit("ERROR: backend/.env does not exist yet.")
    settings = DbCheckSettings()
    _check_dsn("DATABASE_URL", settings.database_url, "buildguard_ai")
    _check_dsn("TEST_DATABASE_URL", settings.test_database_url, "buildguard_ai_test")


if __name__ == "__main__":
    main()
