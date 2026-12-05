"""Secure interactive setup for the least-privilege PostgreSQL role and local .env.

Never prints passwords or secret keys to stdout.
Run from backend/:
    .\.venv\Scripts\python.exe scripts\setup_db_role.py
"""

from __future__ import annotations

import getpass
import secrets
from pathlib import Path
from urllib.parse import quote_plus

import psycopg
from psycopg import sql

APP_ROLE = "buildguard_app"
PRIMARY_DB = "buildguard_ai"
TEST_DB = "buildguard_ai_test"


def _grant_db_privileges(
    host: str,
    port: int,
    admin_user: str,
    admin_password: str,
    db_name: str,
) -> None:
    """Apply least-privilege database and public schema grants to buildguard_app."""
    with psycopg.connect(
        host=host,
        port=port,
        user=admin_user,
        password=admin_password,
        dbname=db_name,
        autocommit=True,
    ) as conn:
        with conn.cursor() as cur:
            cur.execute(
                sql.SQL("GRANT CONNECT, TEMP ON DATABASE {} TO {}").format(
                    sql.Identifier(db_name),
                    sql.Identifier(APP_ROLE),
                )
            )
            cur.execute(
                sql.SQL("GRANT USAGE, CREATE ON SCHEMA public TO {}").format(
                    sql.Identifier(APP_ROLE)
                )
            )
            cur.execute(
                sql.SQL(
                    "GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO {}"
                ).format(sql.Identifier(APP_ROLE))
            )
            cur.execute(
                sql.SQL(
                    "GRANT USAGE, SELECT, UPDATE ON ALL SEQUENCES IN SCHEMA public TO {}"
                ).format(sql.Identifier(APP_ROLE))
            )
            cur.execute(
                sql.SQL(
                    "ALTER DEFAULT PRIVILEGES IN SCHEMA public "
                    "GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO {}"
                ).format(sql.Identifier(APP_ROLE))
            )
            cur.execute(
                sql.SQL(
                    "ALTER DEFAULT PRIVILEGES IN SCHEMA public "
                    "GRANT USAGE, SELECT, UPDATE ON SEQUENCES TO {}"
                ).format(sql.Identifier(APP_ROLE))
            )


def _verify_app_connection(
    host: str,
    port: int,
    app_password: str,
    db_name: str,
) -> None:
    """Verify connection as buildguard_app without exposing credentials."""
    with psycopg.connect(
        host=host,
        port=port,
        user=APP_ROLE,
        password=app_password,
        dbname=db_name,
    ) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT current_user, current_database()")
            row = cur.fetchone()
            if not row or row[0] != APP_ROLE or row[1] != db_name:
                raise RuntimeError(f"Unexpected database identity check result for {db_name}")


def _write_env_file(
    env_path: Path,
    host: str,
    port: int,
    app_password: str,
) -> None:
    """Create or safely update backend/.env with URL-encoded credentials."""
    encoded_password = quote_plus(app_password)
    jwt_secret = secrets.token_urlsafe(48)
    database_url = (
        f"postgresql+psycopg://{APP_ROLE}:{encoded_password}@{host}:{port}/{PRIMARY_DB}"
    )
    test_database_url = (
        f"postgresql+psycopg://{APP_ROLE}:{encoded_password}@{host}:{port}/{TEST_DB}"
    )

    content = (
        "# Local development environment (private - never commit to Git)\n"
        "APP_NAME=BuildGuard AI Backend\n"
        "APP_ENV=development\n"
        "API_V1_PREFIX=/api/v1\n"
        "HOST=0.0.0.0\n"
        "PORT=8000\n"
        'CORS_ORIGINS=["http://localhost:5173","http://127.0.0.1:5173"]\n'
        f"DATABASE_URL={database_url}\n"
        f"TEST_DATABASE_URL={test_database_url}\n"
        f"JWT_SECRET_KEY={jwt_secret}\n"
        "JWT_ALGORITHM=HS256\n"
        "ACCESS_TOKEN_EXPIRE_MINUTES=15\n"
        "REFRESH_TOKEN_EXPIRE_DAYS=14\n"
        "LOGIN_RATE_LIMIT_ATTEMPTS=5\n"
        "LOGIN_RATE_LIMIT_WINDOW_SECONDS=300\n"
        "ACTIVATION_TOKEN_EXPIRE_HOURS=24\n"
        "PASSWORD_RESET_TOKEN_EXPIRE_MINUTES=30\n"
    )
    env_path.write_text(content, encoding="utf-8")


def main() -> None:
    print("BuildGuard AI — Secure PostgreSQL Role & Environment Setup")
    host = input("PostgreSQL host [localhost]: ").strip() or "localhost"
    port_raw = input("PostgreSQL port [5432]: ").strip() or "5432"
    port = int(port_raw)
    admin_user = input("PostgreSQL admin user [postgres]: ").strip() or "postgres"
    admin_password = getpass.getpass(f"Password for PostgreSQL admin '{admin_user}' (hidden): ")
    if not admin_password:
        raise SystemExit("Administrator password cannot be empty.")

    entered_app_pw = getpass.getpass(
        f"New password for '{APP_ROLE}' (hidden, press Enter to auto-generate strong random password): "
    )
    if entered_app_pw:
        confirm_pw = getpass.getpass(f"Confirm password for '{APP_ROLE}' (hidden): ")
        if entered_app_pw != confirm_pw:
            raise SystemExit("Passwords did not match. Aborting.")
        app_password = entered_app_pw
    else:
        app_password = secrets.token_urlsafe(24)
        print(f"Generated high-entropy random password for '{APP_ROLE}' (stored directly in backend/.env).")

    with psycopg.connect(
        host=host,
        port=port,
        user=admin_user,
        password=admin_password,
        dbname="postgres",
        autocommit=True,
    ) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (APP_ROLE,))
            role_exists = cur.fetchone() is not None
            if not role_exists:
                cur.execute(
                    sql.SQL(
                        "CREATE ROLE {} WITH LOGIN PASSWORD {} "
                        "NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION"
                    ).format(sql.Identifier(APP_ROLE), sql.Literal(app_password))
                )
                print(f"Created least-privilege role '{APP_ROLE}'.")
            else:
                cur.execute(
                    sql.SQL(
                        "ALTER ROLE {} WITH LOGIN PASSWORD {} "
                        "NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION"
                    ).format(sql.Identifier(APP_ROLE), sql.Literal(app_password))
                )
                print(f"Updated least-privilege role '{APP_ROLE}'.")

            for db_name in (PRIMARY_DB, TEST_DB):
                cur.execute("SELECT 1 FROM pg_database WHERE datname = %s", (db_name,))
                if cur.fetchone() is None:
                    cur.execute(
                        sql.SQL("CREATE DATABASE {}").format(sql.Identifier(db_name))
                    )
                    print(f"Created database '{db_name}'.")
                else:
                    print(f"Verified database '{db_name}' exists.")

    for db_name in (PRIMARY_DB, TEST_DB):
        _grant_db_privileges(host, port, admin_user, admin_password, db_name)
        _verify_app_connection(host, port, app_password, db_name)
        print(f"Verified '{APP_ROLE}' least-privilege access to '{db_name}'.")

    env_path = Path(__file__).resolve().parents[1] / ".env"
    if env_path.exists():
        overwrite = input(f"{env_path} already exists. Overwrite? [y/N]: ").strip().lower()
        if overwrite != "y":
            print("Preserved existing backend/.env without modification.")
            return

    _write_env_file(env_path, host, port, app_password)
    print(f"Privately wrote configuration to {env_path} (not tracked by Git).")


if __name__ == "__main__":
    main()
