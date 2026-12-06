"""Comprehensive integration tests against isolated PostgreSQL test database."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.core.security import create_access_token, hash_password
from app.modules.audit.models import AuditLog
from app.modules.identity.models import (
    AccountActivationToken,
    Company,
    EmployeeProfile,
    User,
)
from app.modules.identity.service import ensure_role


def _seed_user(
    db: Session,
    *,
    company_name: str,
    company_slug: str,
    email: str,
    password: str,
    role_name: str,
    full_name: str,
    status: str = "ACTIVE",
    is_active: bool = True,
) -> tuple[Company, User]:
    company = db.scalar(select(Company).where(Company.slug == company_slug))
    if company is None:
        company = Company(name=company_name, slug=company_slug, status="ACTIVE")
        db.add(company)
        db.flush()

    role = ensure_role(db, role_name)
    user = User(
        company_id=company.id,
        role_id=role.id,
        email=email.lower(),
        password_hash=hash_password(password),
        status=status,
        is_active=is_active,
        token_version=1,
    )
    db.add(user)
    db.flush()

    profile = EmployeeProfile(
        company_id=company.id,
        user_id=user.id,
        full_name=full_name,
        designation=role_name.title(),
    )
    db.add(profile)
    db.commit()
    db.refresh(company)
    db.refresh(user)
    return company, user


def _login(client: TestClient, email: str, password: str):
    return client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )


def test_health_and_database_readiness(client: TestClient) -> None:
    liveness = client.get("/api/v1/health")
    assert liveness.status_code == 200
    assert liveness.json() == {"status": "ok", "service": "BuildGuard AI Backend"}

    readiness = client.get("/api/v1/health/ready")
    assert readiness.status_code == 200
    assert readiness.json() == {
        "status": "ready",
        "service": "BuildGuard AI Backend",
        "database": "connected",
    }


def test_successful_login_and_me_endpoint(
    client: TestClient, db_session: Session
) -> None:
    company, user = _seed_user(
        db_session,
        company_name="Skyline Builders",
        company_slug="skyline-builders",
        email="admin@skyline.in",
        password="StrongPassword123",
        role_name="ADMIN",
        full_name="Aarav Mehta",
    )

    resp = _login(client, "admin@skyline.in", "StrongPassword123")
    assert resp.status_code == 200
    body = resp.json()
    assert body["token_type"] == "bearer"
    assert body["access_token"]
    assert body["refresh_token"]
    assert body["user"]["email"] == "admin@skyline.in"
    assert body["user"]["role"] == "ADMIN"
    assert body["user"]["company"]["id"] == str(company.id)

    me_resp = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {body['access_token']}"},
    )
    assert me_resp.status_code == 200
    assert me_resp.json()["id"] == str(user.id)
    assert me_resp.json()["profile"]["full_name"] == "Aarav Mehta"

    audit = db_session.scalar(
        select(AuditLog).where(
            AuditLog.actor_user_id == user.id,
            AuditLog.action == "AUTH_LOGIN_SUCCESS",
        )
    )
    assert audit is not None


def test_incorrect_password_and_login_rate_limiting(
    client: TestClient, db_session: Session
) -> None:
    _seed_user(
        db_session,
        company_name="Apex Realty",
        company_slug="apex-realty",
        email="sales@apex.in",
        password="CorrectPassword99",
        role_name="SALESPERSON",
        full_name="Riya Sharma",
    )

    settings = get_settings()
    for _ in range(settings.login_rate_limit_attempts):
        bad_resp = _login(client, "sales@apex.in", "WrongPassword1")
        assert bad_resp.status_code == 401

    blocked_resp = _login(client, "sales@apex.in", "CorrectPassword99")
    assert blocked_resp.status_code == 429
    assert int(blocked_resp.headers["retry-after"]) >= 1

    rate_audit = db_session.scalar(
        select(AuditLog).where(AuditLog.action == "AUTH_LOGIN_RATE_LIMITED")
    )
    assert rate_audit is not None


def test_disabled_employee_login_and_immediate_token_invalidation(
    client: TestClient, db_session: Session
) -> None:
    _, admin = _seed_user(
        db_session,
        company_name="Crest Homes",
        company_slug="crest-homes",
        email="admin@crest.in",
        password="AdminPassword123",
        role_name="ADMIN",
        full_name="Admin User",
    )
    _, sales = _seed_user(
        db_session,
        company_name="Crest Homes",
        company_slug="crest-homes",
        email="rep@crest.in",
        password="SalesPassword123",
        role_name="SALESPERSON",
        full_name="Sales Rep",
    )

    admin_tokens = _login(client, "admin@crest.in", "AdminPassword123").json()
    sales_tokens = _login(client, "rep@crest.in", "SalesPassword123").json()

    disable_resp = client.patch(
        f"/api/v1/employees/{sales.id}/status",
        json={"status": "DISABLED"},
        headers={"Authorization": f"Bearer {admin_tokens['access_token']}"},
    )
    assert disable_resp.status_code == 200
    assert disable_resp.json()["status"] == "DISABLED"
    assert disable_resp.json()["is_active"] is False

    # Existing access token must be rejected immediately (token_version incremented)
    me_after_disable = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {sales_tokens['access_token']}"},
    )
    assert me_after_disable.status_code in (401, 403)

    # Fresh login with valid password must be rejected
    login_after_disable = _login(client, "rep@crest.in", "SalesPassword123")
    assert login_after_disable.status_code == 403

    # Refresh token must be rejected
    refresh_after_disable = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": sales_tokens["refresh_token"]},
    )
    assert refresh_after_disable.status_code in (401, 403)

    assert admin.id != sales.id


def test_expired_access_token_rejected(
    client: TestClient, db_session: Session
) -> None:
    company, user = _seed_user(
        db_session,
        company_name="Metro Infra",
        company_slug="metro-infra",
        email="admin@metro.in",
        password="StrongPassword123",
        role_name="ADMIN",
        full_name="Vikram Patel",
    )
    settings = get_settings()
    expired_token, _ = create_access_token(
        user_id=user.id,
        company_id=company.id,
        role="ADMIN",
        token_version=user.token_version,
        settings=settings,
        expires_delta=timedelta(seconds=-30),
    )

    resp = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {expired_token}"},
    )
    assert resp.status_code == 401
    assert "expired" in resp.json()["detail"].lower()


def test_refresh_token_rotation_and_reuse_detection(
    client: TestClient, db_session: Session
) -> None:
    _, user = _seed_user(
        db_session,
        company_name="Horizon Estates",
        company_slug="horizon-estates",
        email="user@horizon.in",
        password="StrongPassword123",
        role_name="SALESPERSON",
        full_name="Neha Joshi",
    )

    login_data = _login(client, "user@horizon.in", "StrongPassword123").json()
    refresh_1 = login_data["refresh_token"]

    rotate_resp = client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_1})
    assert rotate_resp.status_code == 200
    refresh_2 = rotate_resp.json()["refresh_token"]
    assert refresh_2 != refresh_1

    # Replay of already-rotated refresh_1 triggers family revocation
    replay_resp = client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_1})
    assert replay_resp.status_code == 401

    # Child refresh_2 from the compromised family is also revoked
    revoked_child_resp = client.post(
        "/api/v1/auth/refresh", json={"refresh_token": refresh_2}
    )
    assert revoked_child_resp.status_code == 401

    reuse_audit = db_session.scalar(
        select(AuditLog).where(
            AuditLog.actor_user_id == user.id,
            AuditLog.action == "AUTH_REFRESH_REUSE_DETECTED",
        )
    )
    assert reuse_audit is not None


def test_unauthorized_admin_access_blocked_for_salesperson(
    client: TestClient, db_session: Session
) -> None:
    _, sales = _seed_user(
        db_session,
        company_name="Aura Developers",
        company_slug="aura-dev",
        email="sales@aura.in",
        password="StrongPassword123",
        role_name="SALESPERSON",
        full_name="Karan Deshmukh",
    )

    token = _login(client, "sales@aura.in", "StrongPassword123").json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    create_resp = client.post(
        "/api/v1/employees",
        json={
            "email": "rogueadmin@aura.in",
            "full_name": "Rogue Admin",
            "role": "ADMIN",
        },
        headers=headers,
    )
    assert create_resp.status_code == 403

    list_resp = client.get("/api/v1/employees", headers=headers)
    assert list_resp.status_code == 403

    patch_resp = client.patch(
        f"/api/v1/employees/{sales.id}/status",
        json={"status": "DISABLED"},
        headers=headers,
    )
    assert patch_resp.status_code == 403


def test_cross_company_data_access_rejected(
    client: TestClient, db_session: Session
) -> None:
    company_a, _ = _seed_user(
        db_session,
        company_name="Builder Alpha",
        company_slug="builder-alpha",
        email="admin@alpha.in",
        password="StrongPassword123",
        role_name="ADMIN",
        full_name="Alpha Admin",
    )
    company_b, rep_b = _seed_user(
        db_session,
        company_name="Builder Beta",
        company_slug="builder-beta",
        email="rep@beta.in",
        password="StrongPassword123",
        role_name="SALESPERSON",
        full_name="Beta Rep",
    )

    token_a = _login(client, "admin@alpha.in", "StrongPassword123").json()["access_token"]
    headers_a = {"Authorization": f"Bearer {token_a}"}

    list_a = client.get("/api/v1/employees", headers=headers_a)
    assert list_a.status_code == 200
    listed_ids = {item["id"] for item in list_a.json()}
    listed_companies = {item["company_id"] for item in list_a.json()}
    assert listed_companies == {str(company_a.id)}
    assert str(rep_b.id) not in listed_ids

    cross_patch = client.patch(
        f"/api/v1/employees/{rep_b.id}/status",
        json={"status": "DISABLED"},
        headers=headers_a,
    )
    assert cross_patch.status_code == 404

    db_session.expire_all()
    persisted_rep_b = db_session.scalar(select(User).where(User.id == rep_b.id))
    assert persisted_rep_b is not None
    assert persisted_rep_b.company_id == company_b.id
    assert persisted_rep_b.status == "ACTIVE"
    assert persisted_rep_b.is_active is True


def test_employee_creation_and_activation_lifecycle(
    client: TestClient, db_session: Session
) -> None:
    _seed_user(
        db_session,
        company_name="Lotus Realty",
        company_slug="lotus-realty",
        email="admin@lotus.in",
        password="StrongPassword123",
        role_name="ADMIN",
        full_name="Lotus Admin",
    )

    admin_token = _login(client, "admin@lotus.in", "StrongPassword123").json()[
        "access_token"
    ]

    create_resp = client.post(
        "/api/v1/employees",
        json={
            "email": "newrep@lotus.in",
            "full_name": "Priya Kulkarni",
            "phone": "+919820012345",
            "employee_code": "LOT-007",
            "designation": "Senior Sales Executive",
            "role": "SALESPERSON",
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert create_resp.status_code == 201
    created = create_resp.json()
    assert created["status"] == "PENDING_ACTIVATION"
    assert created["is_active"] is False
    activation_token = created["activation_token"]
    assert activation_token

    # Activate employee account
    activate_resp = client.post(
        "/api/v1/auth/activate",
        json={"token": activation_token, "password": "ActivatedPass2026"},
    )
    assert activate_resp.status_code == 200
    assert activate_resp.json()["email"] == "newrep@lotus.in"
    assert activate_resp.json()["role"] == "SALESPERSON"

    # Token reuse must fail
    reuse_activate = client.post(
        "/api/v1/auth/activate",
        json={"token": activation_token, "password": "AnotherPass2026"},
    )
    assert reuse_activate.status_code == 400

    # Activated employee can log in
    rep_login = _login(client, "newrep@lotus.in", "ActivatedPass2026")
    assert rep_login.status_code == 200
    assert rep_login.json()["user"]["status"] == "ACTIVE"


def test_logout_revokes_refresh_and_access_tokens(
    client: TestClient, db_session: Session
) -> None:
    _seed_user(
        db_session,
        company_name="Prime Towers",
        company_slug="prime-towers",
        email="rep@prime.in",
        password="StrongPassword123",
        role_name="SALESPERSON",
        full_name="Suresh Nair",
    )

    tokens = _login(client, "rep@prime.in", "StrongPassword123").json()
    access_token = tokens["access_token"]
    refresh_token = tokens["refresh_token"]

    logout_resp = client.post(
        "/api/v1/auth/logout",
        json={"refresh_token": refresh_token, "revoke_all": True},
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert logout_resp.status_code == 200

    me_after_logout = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert me_after_logout.status_code == 401

    refresh_after_logout = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": refresh_token},
    )
    assert refresh_after_logout.status_code == 401


def test_change_password_and_database_persistence(
    client: TestClient, db_session_factory: sessionmaker[Session]
) -> None:
    with db_session_factory() as db:
        _, user = _seed_user(
            db,
            company_name="Vertex Realty",
            company_slug="vertex-realty",
            email="admin@vertex.in",
            password="InitialPassword123",
            role_name="ADMIN",
            full_name="Pooja Verma",
        )
        user_id = user.id

    tokens = _login(client, "admin@vertex.in", "InitialPassword123").json()

    change_resp = client.post(
        "/api/v1/auth/change-password",
        json={
            "current_password": "InitialPassword123",
            "new_password": "UpdatedPassword456",
        },
        headers={"Authorization": f"Bearer {tokens['access_token']}"},
    )
    assert change_resp.status_code == 200

    # Old access token and old password both rejected
    assert (
        client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {tokens['access_token']}"},
        ).status_code
        == 401
    )
    assert _login(client, "admin@vertex.in", "InitialPassword123").status_code == 401

    # Fresh login succeeds and persists across separate DB session
    new_login = _login(client, "admin@vertex.in", "UpdatedPassword456")
    assert new_login.status_code == 200

    with db_session_factory() as fresh_db:
        persisted_user = fresh_db.scalar(select(User).where(User.id == user_id))
        assert persisted_user is not None
        assert persisted_user.password_hash.startswith("$argon2id$")
        assert persisted_user.last_login_at is not None
        audit_actions = set(
            fresh_db.scalars(
                select(AuditLog.action).where(AuditLog.actor_user_id == user_id)
            ).all()
        )
        assert "AUTH_PASSWORD_CHANGED" in audit_actions
        assert "AUTH_LOGIN_SUCCESS" in audit_actions


def test_web_admin_cookie_auth_csrf_and_salesperson_rejection(
    client: TestClient, db_session: Session
) -> None:
    _seed_user(
        db_session,
        company_name="Crown Builders",
        company_slug="crown-builders",
        email="admin@crown.in",
        password="AdminPassword123",
        role_name="ADMIN",
        full_name="Crown Admin",
    )
    _seed_user(
        db_session,
        company_name="Crown Builders",
        company_slug="crown-builders",
        email="sales@crown.in",
        password="SalesPassword123",
        role_name="SALESPERSON",
        full_name="Crown Sales",
    )

    # Salesperson must be denied web admin portal access
    sales_web_resp = client.post(
        "/api/v1/auth/login",
        json={
            "email": "sales@crown.in",
            "password": "SalesPassword123",
            "client_type": "WEB_ADMIN",
        },
    )
    assert sales_web_resp.status_code == 403

    # Admin web login sets HttpOnly refresh cookie + CSRF cookie and omits refresh_token in JSON
    admin_web_resp = client.post(
        "/api/v1/auth/login",
        json={
            "email": "admin@crown.in",
            "password": "AdminPassword123",
            "client_type": "WEB_ADMIN",
        },
    )
    assert admin_web_resp.status_code == 200
    body = admin_web_resp.json()
    assert body["refresh_token"] is None
    assert body["access_token"]
    assert "bg_refresh_token" in admin_web_resp.cookies
    assert "bg_csrf_token" in admin_web_resp.cookies

    # Refresh without CSRF header must fail
    no_csrf_refresh = client.post("/api/v1/auth/refresh")
    assert no_csrf_refresh.status_code == 403

    # Refresh with matching X-CSRF-Token succeeds and rotates cookies
    csrf_val = admin_web_resp.cookies["bg_csrf_token"]
    ok_refresh = client.post(
        "/api/v1/auth/refresh",
        headers={"X-CSRF-Token": csrf_val},
    )
    assert ok_refresh.status_code == 200
    assert ok_refresh.json()["refresh_token"] is None
    assert ok_refresh.json()["access_token"]
    new_csrf_val = ok_refresh.cookies["bg_csrf_token"]

    # Logout with matching CSRF header revokes session and clears cookies
    logout_resp = client.post(
        "/api/v1/auth/logout",
        headers={
            "Authorization": f"Bearer {ok_refresh.json()['access_token']}",
            "X-CSRF-Token": new_csrf_val,
        },
    )
    assert logout_resp.status_code == 200
    assert client.post("/api/v1/auth/refresh", headers={"X-CSRF-Token": new_csrf_val}).status_code == 401


def test_activation_validate_regenerate_revoke_and_expiry_flows(
    client: TestClient, db_session: Session
) -> None:
    _seed_user(
        db_session,
        company_name="Crest Realty",
        company_slug="crest-realty",
        email="admin@crest.in",
        password="AdminPassword123",
        role_name="ADMIN",
        full_name="Crest Admin",
    )
    admin_token = _login(client, "admin@crest.in", "AdminPassword123").json()[
        "access_token"
    ]
    headers = {"Authorization": f"Bearer {admin_token}"}

    created = client.post(
        "/api/v1/employees",
        json={
            "email": "pending@crest.in",
            "full_name": "Karan Desai",
            "role": "SALESPERSON",
        },
        headers=headers,
    )
    assert created.status_code == 201
    emp_id = created.json()["id"]
    first_token = created.json()["activation_token"]

    # Non-destructive validation succeeds and preserves single-use state
    validate_ok = client.get(
        "/api/v1/auth/activate/validate",
        params={"token": first_token},
    )
    assert validate_ok.status_code == 200
    v_body = validate_ok.json()
    assert v_body["valid"] is True
    assert v_body["email"] == "pending@crest.in"
    assert v_body["company_name"] == "Crest Realty"
    assert v_body["role"] == "SALESPERSON"

    # Unknown token is rejected
    assert (
        client.get(
            "/api/v1/auth/activate/validate",
            params={"token": "not-a-valid-token"},
        ).status_code
        == 400
    )

    # Regenerating invalidates old token and issues a new working token
    regen = client.post(
        f"/api/v1/employees/{emp_id}/activation-token/regenerate",
        headers=headers,
    )
    assert regen.status_code == 200
    second_token = regen.json()["activation_token"]
    assert second_token
    assert second_token != first_token

    assert (
        client.get(
            "/api/v1/auth/activate/validate",
            params={"token": first_token},
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/api/v1/auth/activate",
            json={"token": first_token, "password": "ValidPassword123"},
        ).status_code
        == 400
    )
    assert (
        client.get(
            "/api/v1/auth/activate/validate",
            params={"token": second_token},
        ).status_code
        == 200
    )

    # Revoking cancels pending activation link
    revoke = client.post(
        f"/api/v1/employees/{emp_id}/activation-token/revoke",
        headers=headers,
    )
    assert revoke.status_code == 200
    assert (
        client.get(
            "/api/v1/auth/activate/validate",
            params={"token": second_token},
        ).status_code
        == 400
    )

    # Regenerate again and test expiry rejection
    regen_again = client.post(
        f"/api/v1/employees/{emp_id}/activation-token/regenerate",
        headers=headers,
    )
    assert regen_again.status_code == 200
    third_token = regen_again.json()["activation_token"]

    token_row = db_session.scalar(
        select(AccountActivationToken).where(
            AccountActivationToken.user_id == uuid.UUID(emp_id),
            AccountActivationToken.used_at.is_(None),
        )
    )
    assert token_row is not None
    token_row.expires_at = datetime.now(timezone.utc) - timedelta(minutes=5)
    db_session.commit()

    assert (
        client.get(
            "/api/v1/auth/activate/validate",
            params={"token": third_token},
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/api/v1/auth/activate",
            json={"token": third_token, "password": "ValidPassword123"},
        ).status_code
        == 400
    )

    # Issue final fresh token, activate cleanly, and verify single-use + login
    final_regen = client.post(
        f"/api/v1/employees/{emp_id}/activation-token/regenerate",
        headers=headers,
    )
    assert final_regen.status_code == 200
    final_token = final_regen.json()["activation_token"]

    activate = client.post(
        "/api/v1/auth/activate",
        json={"token": final_token, "password": "ActivatedUser2026"},
    )
    assert activate.status_code == 200
    assert (
        client.post(
            "/api/v1/auth/activate",
            json={"token": final_token, "password": "AnotherUser2026"},
        ).status_code
        == 400
    )
    assert _login(client, "pending@crest.in", "ActivatedUser2026").status_code == 200


def test_admin_self_disable_and_last_admin_protection(
    client: TestClient, db_session: Session
) -> None:
    _, admin_one = _seed_user(
        db_session,
        company_name="Fortress Homes",
        company_slug="fortress-homes",
        email="admin1@fortress.in",
        password="AdminPassword123",
        role_name="ADMIN",
        full_name="Primary Admin",
    )
    headers_one = {
        "Authorization": f"Bearer {_login(client, 'admin1@fortress.in', 'AdminPassword123').json()['access_token']}"
    }

    # Sole active admin cannot disable themselves
    self_disable = client.patch(
        f"/api/v1/employees/{admin_one.id}/status",
        json={"status": "DISABLED"},
        headers=headers_one,
    )
    assert self_disable.status_code == 400

    # Create second admin + pending salesperson
    pending_rep = client.post(
        "/api/v1/employees",
        json={
            "email": "rep@fortress.in",
            "full_name": "Pending Rep",
            "role": "SALESPERSON",
        },
        headers=headers_one,
    )
    assert pending_rep.status_code == 201
    pending_rep_id = pending_rep.json()["id"]

    # Cannot bypass activation directly via status update
    bypass_resp = client.patch(
        f"/api/v1/employees/{pending_rep_id}/status",
        json={"status": "ACTIVE"},
        headers=headers_one,
    )
    assert bypass_resp.status_code == 400

    created_admin2 = client.post(
        "/api/v1/employees",
        json={
            "email": "admin2@fortress.in",
            "full_name": "Secondary Admin",
            "role": "ADMIN",
        },
        headers=headers_one,
    )
    assert created_admin2.status_code == 201
    admin2_id = created_admin2.json()["id"]
    admin2_token = created_admin2.json()["activation_token"]

    assert (
        client.post(
            "/api/v1/auth/activate",
            json={"token": admin2_token, "password": "SecondAdminPass123"},
        ).status_code
        == 200
    )

    headers_two = {
        "Authorization": f"Bearer {_login(client, 'admin2@fortress.in', 'SecondAdminPass123').json()['access_token']}"
    }

    # Self-disable still blocked even when a second admin exists
    admin2_self = client.patch(
        f"/api/v1/employees/{admin2_id}/status",
        json={"status": "DISABLED"},
        headers=headers_two,
    )
    assert admin2_self.status_code == 400

    # First admin CAN disable second admin while staying active
    disable_other_admin = client.patch(
        f"/api/v1/employees/{admin2_id}/status",
        json={"status": "DISABLED"},
        headers=headers_one,
    )
    assert disable_other_admin.status_code == 200
    assert disable_other_admin.json()["status"] == "DISABLED"

    # Now admin2 cannot log in, and admin1 is again sole active admin
    assert _login(client, "admin2@fortress.in", "SecondAdminPass123").status_code == 403
    last_admin_self = client.patch(
        f"/api/v1/employees/{admin_one.id}/status",
        json={"status": "DISABLED"},
        headers=headers_one,
    )
    assert last_admin_self.status_code == 400


