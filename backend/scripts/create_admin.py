"""Secure interactive CLI to provision the first builder company and ADMIN user.

Never prints passwords or uses predictable default passwords.
Run from backend/:
    .\.venv\Scripts\python.exe scripts\create_admin.py
"""

from __future__ import annotations

import getpass
import re
import sys
from pathlib import Path

from sqlalchemy import select

# Ensure backend/ is on sys.path when executed directly
BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.security import hash_password, validate_password_strength  # noqa: E402
from app.db.session import get_session_factory  # noqa: E402
from app.modules.audit.service import record_audit_log  # noqa: E402
from app.modules.identity.models import Company, EmployeeProfile, User  # noqa: E402
from app.modules.identity.service import ensure_role, normalize_email  # noqa: E402


def _slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.strip().lower()).strip("-")
    return slug or "builder-company"


def main() -> None:
    print("BuildGuard AI — Initial Company & Administrator Provisioning")
    company_name = input("Builder company name: ").strip()
    if len(company_name) < 2:
        raise SystemExit("Company name must be at least 2 characters.")

    default_slug = _slugify(company_name)
    company_slug = input(f"Company slug [{default_slug}]: ").strip().lower() or default_slug

    full_name = input("Administrator full name: ").strip()
    if len(full_name) < 2:
        raise SystemExit("Administrator full name must be at least 2 characters.")

    email_raw = input("Administrator email: ").strip()
    email = normalize_email(email_raw)
    if "@" not in email or "." not in email.split("@")[-1]:
        raise SystemExit("Please enter a valid email address.")

    phone = input("Administrator phone (optional): ").strip() or None

    password = getpass.getpass("Administrator password (hidden, min 10 chars with upper/lower/digit): ")
    confirm_password = getpass.getpass("Confirm administrator password (hidden): ")
    if password != confirm_password:
        raise SystemExit("Passwords did not match. Aborting.")

    try:
        validate_password_strength(password)
    except ValueError as exc:
        raise SystemExit(f"Password rejected: {exc}") from exc

    session_factory = get_session_factory()
    with session_factory() as db:
        if db.scalar(select(User.id).where(User.email == email)) is not None:
            raise SystemExit(f"A user with email '{email}' already exists.")

        company = db.scalar(select(Company).where(Company.slug == company_slug))
        if company is None:
            company = Company(name=company_name, slug=company_slug, status="ACTIVE")
            db.add(company)
            db.flush()
            created_company = True
        else:
            created_company = False
            confirm_attach = (
                input(
                    f"Company '{company.name}' (slug '{company.slug}') already exists. "
                    "Provision new ADMIN inside this company? [y/N]: "
                )
                .strip()
                .lower()
            )
            if confirm_attach != "y":
                raise SystemExit("Aborted without changes.")

        admin_role = ensure_role(db, "ADMIN")
        ensure_role(db, "SALESPERSON")

        admin_user = User(
            company_id=company.id,
            role_id=admin_role.id,
            email=email,
            password_hash=hash_password(password),
            status="ACTIVE",
            is_active=True,
            token_version=1,
        )
        db.add(admin_user)
        db.flush()

        profile = EmployeeProfile(
            company_id=company.id,
            user_id=admin_user.id,
            full_name=full_name,
            phone=phone,
            designation="Administrator",
        )
        db.add(profile)

        record_audit_log(
            db,
            company_id=company.id,
            actor_user_id=admin_user.id,
            actor_role="ADMIN",
            action="COMPANY_ADMIN_PROVISIONED",
            resource_type="user",
            resource_id=str(admin_user.id),
            details={"company_created": created_company, "company_slug": company.slug},
        )
        db.commit()

        print("Provisioning succeeded:")
        print(f"  Company ID   : {company.id}")
        print(f"  Company Slug : {company.slug}")
        print(f"  Admin User ID: {admin_user.id}")
        print(f"  Admin Email  : {admin_user.email}")
        print("  Role         : ADMIN")


if __name__ == "__main__":
    main()
