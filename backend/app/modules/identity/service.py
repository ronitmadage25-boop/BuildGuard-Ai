"""Business logic for identity, authentication, token rotation, and employee management."""

from __future__ import annotations

import secrets
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, status
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, joinedload

from app.core.config import Settings
from app.core.rate_limit import login_rate_limiter
from app.core.security import (
    create_access_token,
    generate_opaque_token,
    hash_password,
    hash_token,
    needs_password_rehash,
    validate_password_strength,
    verify_dummy_password,
    verify_password,
)
from app.modules.audit.service import record_audit_log
from app.modules.identity.models import (
    AccountActivationToken,
    EmployeeProfile,
    RefreshToken,
    Role,
    User,
)
from app.modules.identity.schemas import (
    ActivationTokenIssueResponse,
    ActivationTokenValidateResponse,
    AuthenticatedUserResponse,
    CompanySummary,
    EmployeeCreateRequest,
    EmployeeCreateResponse,
    EmployeeItemResponse,
    EmployeePhoneUpdateRequest,
    EmployeeStatusUpdateRequest,
    ProfileSummary,
    TokenResponse,
)

ROLE_DESCRIPTIONS = {
    "ADMIN": "Company administrator with full web and mobile access",
    "SALESPERSON": "Sales representative scoped to permitted mobile workflows",
}


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def normalize_email(email: str) -> str:
    return email.strip().lower()


def ensure_role(db: Session, role_name: str) -> Role:
    """Return existing Role or seed it idempotently."""
    role = db.scalar(select(Role).where(Role.name == role_name))
    if role is not None:
        return role
    role = Role(name=role_name, description=ROLE_DESCRIPTIONS.get(role_name))
    db.add(role)
    db.flush()
    return role


def serialize_authenticated_user(user: User) -> AuthenticatedUserResponse:
    return AuthenticatedUserResponse(
        id=user.id,
        email=user.email,
        role=user.role.name,
        status=user.status,
        is_active=user.is_active,
        company=CompanySummary.model_validate(user.company),
        profile=ProfileSummary.model_validate(user.profile) if user.profile else None,
        last_login_at=user.last_login_at,
    )


def serialize_employee_item(user: User) -> EmployeeItemResponse:
    profile = user.profile
    return EmployeeItemResponse(
        id=user.id,
        company_id=user.company_id,
        email=user.email,
        role=user.role.name,
        status=user.status,
        is_active=user.is_active,
        full_name=profile.full_name if profile else "",
        phone=profile.phone if profile else None,
        employee_code=profile.employee_code if profile else None,
        designation=profile.designation if profile else None,
        last_login_at=user.last_login_at,
        created_at=user.created_at,
    )


def _issue_session_tokens(
    db: Session,
    *,
    user: User,
    settings: Settings,
    ip_address: str | None,
    user_agent: str | None,
    family_id: uuid.UUID | None = None,
    parent_token_id: uuid.UUID | None = None,
) -> TokenResponse:
    access_token, expires_in = create_access_token(
        user_id=user.id,
        company_id=user.company_id,
        role=user.role.name,
        token_version=user.token_version,
        settings=settings,
    )
    raw_refresh = generate_opaque_token(48)
    refresh_row = RefreshToken(
        company_id=user.company_id,
        user_id=user.id,
        family_id=family_id or uuid.uuid4(),
        token_hash=hash_token(raw_refresh),
        parent_token_id=parent_token_id,
        expires_at=utc_now() + timedelta(days=settings.refresh_token_expire_days),
        ip_address=ip_address,
        user_agent=user_agent[:255] if user_agent else None,
    )
    db.add(refresh_row)
    return TokenResponse(
        access_token=access_token,
        refresh_token=raw_refresh,
        expires_in=expires_in,
        user=serialize_authenticated_user(user),
    )


def authenticate_user(
    db: Session,
    *,
    email: str,
    password: str,
    ip_address: str,
    user_agent: str | None,
    settings: Settings,
    client_type: str | None = None,
) -> TokenResponse:
    """Authenticate email/password with Argon2id, rate limiting, and audit logging."""
    normalized_email = normalize_email(email)
    rate_key = f"{ip_address}:{normalized_email}"
    is_blocked, retry_after = login_rate_limiter.check_blocked(
        rate_key,
        max_attempts=settings.login_rate_limit_attempts,
        window_seconds=settings.login_rate_limit_window_seconds,
    )
    if is_blocked:
        record_audit_log(
            db,
            action="AUTH_LOGIN_RATE_LIMITED",
            resource_type="auth",
            ip_address=ip_address,
            user_agent=user_agent,
            details={"email": normalized_email, "retry_after_seconds": retry_after},
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many failed login attempts. Please try again later.",
            headers={"Retry-After": str(retry_after)},
        )

    user = db.scalar(
        select(User)
        .options(
            joinedload(User.company),
            joinedload(User.role),
            joinedload(User.profile),
        )
        .where(User.email == normalized_email)
    )

    if user is None:
        verify_dummy_password(password)
        login_rate_limiter.record_failure(
            rate_key, window_seconds=settings.login_rate_limit_window_seconds
        )
        record_audit_log(
            db,
            action="AUTH_LOGIN_FAILED",
            resource_type="auth",
            ip_address=ip_address,
            user_agent=user_agent,
            details={"email": normalized_email, "reason": "unknown_email"},
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    if not verify_password(password, user.password_hash):
        login_rate_limiter.record_failure(
            rate_key, window_seconds=settings.login_rate_limit_window_seconds
        )
        record_audit_log(
            db,
            company_id=user.company_id,
            actor_user_id=user.id,
            actor_role=user.role.name,
            action="AUTH_LOGIN_FAILED",
            resource_type="user",
            resource_id=str(user.id),
            ip_address=ip_address,
            user_agent=user_agent,
            details={"reason": "invalid_password"},
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    if not user.is_active or user.status != "ACTIVE" or user.company.status != "ACTIVE":
        record_audit_log(
            db,
            company_id=user.company_id,
            actor_user_id=user.id,
            actor_role=user.role.name,
            action="AUTH_LOGIN_REJECTED_INACTIVE",
            resource_type="user",
            resource_id=str(user.id),
            ip_address=ip_address,
            user_agent=user_agent,
            details={"user_status": user.status, "company_status": user.company.status},
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is disabled or awaiting activation.",
        )

    if client_type == "WEB_ADMIN" and user.role.name != "ADMIN":
        record_audit_log(
            db,
            company_id=user.company_id,
            actor_user_id=user.id,
            actor_role=user.role.name,
            action="AUTH_LOGIN_REJECTED_CLIENT_POLICY",
            resource_type="user",
            resource_id=str(user.id),
            ip_address=ip_address,
            user_agent=user_agent,
            details={"client_type": client_type},
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Web admin portal access is restricted to administrators.",
        )

    login_rate_limiter.reset_key(rate_key)
    if needs_password_rehash(user.password_hash):
        user.password_hash = hash_password(password)
    user.last_login_at = utc_now()

    token_response = _issue_session_tokens(
        db,
        user=user,
        settings=settings,
        ip_address=ip_address,
        user_agent=user_agent,
    )
    record_audit_log(
        db,
        company_id=user.company_id,
        actor_user_id=user.id,
        actor_role=user.role.name,
        action="AUTH_LOGIN_SUCCESS",
        resource_type="user",
        resource_id=str(user.id),
        ip_address=ip_address,
        user_agent=user_agent,
    )
    db.commit()
    return token_response


def refresh_session(
    db: Session,
    *,
    raw_refresh_token: str,
    ip_address: str,
    user_agent: str | None,
    settings: Settings,
) -> TokenResponse:
    """Rotate refresh token securely and revoke token family upon reuse detection."""
    now = utc_now()
    token_row = db.scalar(
        select(RefreshToken)
        .where(RefreshToken.token_hash == hash_token(raw_refresh_token))
        .with_for_update()
    )
    if token_row is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid refresh token.",
        )

    user = db.scalar(
        select(User)
        .options(
            joinedload(User.company),
            joinedload(User.role),
            joinedload(User.profile),
        )
        .where(User.id == token_row.user_id)
    )
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid refresh session.",
        )

    if token_row.used_at is not None or token_row.revoked_at is not None:
        db.execute(
            update(RefreshToken)
            .where(
                RefreshToken.family_id == token_row.family_id,
                RefreshToken.revoked_at.is_(None),
            )
            .values(revoked_at=now)
        )
        user.token_version += 1
        record_audit_log(
            db,
            company_id=user.company_id,
            actor_user_id=user.id,
            actor_role=user.role.name,
            action="AUTH_REFRESH_REUSE_DETECTED",
            resource_type="refresh_token",
            resource_id=str(token_row.family_id),
            ip_address=ip_address,
            user_agent=user_agent,
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token already used or revoked. Re-authentication required.",
        )

    if token_row.expires_at <= now:
        token_row.revoked_at = now
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token has expired.",
        )

    if not user.is_active or user.status != "ACTIVE" or user.company.status != "ACTIVE":
        db.execute(
            update(RefreshToken)
            .where(
                RefreshToken.user_id == user.id,
                RefreshToken.revoked_at.is_(None),
            )
            .values(revoked_at=now)
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is disabled or inactive.",
        )

    token_row.used_at = now
    token_response = _issue_session_tokens(
        db,
        user=user,
        settings=settings,
        ip_address=ip_address,
        user_agent=user_agent,
        family_id=token_row.family_id,
        parent_token_id=token_row.id,
    )
    record_audit_log(
        db,
        company_id=user.company_id,
        actor_user_id=user.id,
        actor_role=user.role.name,
        action="AUTH_TOKEN_REFRESHED",
        resource_type="refresh_token",
        resource_id=str(token_row.id),
        ip_address=ip_address,
        user_agent=user_agent,
    )
    db.commit()
    return token_response


def logout_session(
    db: Session,
    *,
    current_user: User,
    raw_refresh_token: str | None,
    revoke_all: bool,
    ip_address: str,
    user_agent: str | None,
) -> None:
    """Revoke active refresh tokens and increment token_version to invalidate access tokens."""
    now = utc_now()
    if raw_refresh_token and not revoke_all:
        token_row = db.scalar(
            select(RefreshToken).where(
                RefreshToken.token_hash == hash_token(raw_refresh_token),
                RefreshToken.user_id == current_user.id,
                RefreshToken.company_id == current_user.company_id,
            )
        )
        if token_row is not None:
            db.execute(
                update(RefreshToken)
                .where(
                    RefreshToken.family_id == token_row.family_id,
                    RefreshToken.revoked_at.is_(None),
                )
                .values(revoked_at=now)
            )
    else:
        db.execute(
            update(RefreshToken)
            .where(
                RefreshToken.user_id == current_user.id,
                RefreshToken.company_id == current_user.company_id,
                RefreshToken.revoked_at.is_(None),
            )
            .values(revoked_at=now)
        )

    current_user.token_version += 1
    record_audit_log(
        db,
        company_id=current_user.company_id,
        actor_user_id=current_user.id,
        actor_role=current_user.role.name,
        action="AUTH_LOGOUT",
        resource_type="user",
        resource_id=str(current_user.id),
        ip_address=ip_address,
        user_agent=user_agent,
        details={"revoke_all": revoke_all},
    )
    db.commit()


def change_user_password(
    db: Session,
    *,
    current_user: User,
    current_password: str,
    new_password: str,
    ip_address: str,
    user_agent: str | None,
) -> None:
    """Verify current password, enforce complexity, and revoke active sessions."""
    if not verify_password(current_password, current_user.password_hash):
        record_audit_log(
            db,
            company_id=current_user.company_id,
            actor_user_id=current_user.id,
            actor_role=current_user.role.name,
            action="AUTH_PASSWORD_CHANGE_FAILED",
            resource_type="user",
            resource_id=str(current_user.id),
            ip_address=ip_address,
            user_agent=user_agent,
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect.",
        )

    if current_password == new_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="New password must differ from your current password.",
        )

    try:
        validate_password_strength(new_password)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    now = utc_now()
    current_user.password_hash = hash_password(new_password)
    current_user.token_version += 1
    db.execute(
        update(RefreshToken)
        .where(
            RefreshToken.user_id == current_user.id,
            RefreshToken.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )
    record_audit_log(
        db,
        company_id=current_user.company_id,
        actor_user_id=current_user.id,
        actor_role=current_user.role.name,
        action="AUTH_PASSWORD_CHANGED",
        resource_type="user",
        resource_id=str(current_user.id),
        ip_address=ip_address,
        user_agent=user_agent,
    )
    db.commit()


def _invalidate_pending_activation_tokens(
    db: Session,
    *,
    user_id: uuid.UUID,
    now: datetime,
) -> int:
    """Mark any unused activation tokens for a user as invalidated."""
    res = db.execute(
        update(AccountActivationToken)
        .where(
            AccountActivationToken.user_id == user_id,
            AccountActivationToken.used_at.is_(None),
        )
        .values(used_at=now)
    )
    return int(res.rowcount or 0)


def _lookup_activation_for_user(
    db: Session,
    *,
    raw_token: str,
    lock_row: bool,
) -> tuple[AccountActivationToken, User]:
    stmt = select(AccountActivationToken).where(
        AccountActivationToken.token_hash == hash_token(raw_token.strip())
    )
    if lock_row:
        stmt = stmt.with_for_update()

    activation = db.scalar(stmt)
    if activation is None or activation.used_at is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid, revoked, or already used activation token.",
        )

    now = utc_now()
    if activation.expires_at <= now:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Activation token has expired. Ask your administrator to issue a new activation link.",
        )

    user = db.scalar(
        select(User)
        .options(
            joinedload(User.company),
            joinedload(User.role),
            joinedload(User.profile),
        )
        .where(
            User.id == activation.user_id,
            User.company_id == activation.company_id,
        )
    )
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Associated user account was not found.",
        )
    if user.status == "DISABLED" or user.company.status != "ACTIVE":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is disabled and cannot be activated.",
        )
    if user.status == "ACTIVE" and user.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Account is already active.",
        )
    return activation, user


def validate_activation_token(
    db: Session,
    *,
    raw_token: str,
) -> ActivationTokenValidateResponse:
    """Validate an employee activation token without consuming it."""
    activation, user = _lookup_activation_for_user(
        db, raw_token=raw_token, lock_row=False
    )
    return ActivationTokenValidateResponse(
        valid=True,
        email=user.email,
        full_name=user.profile.full_name if user.profile else user.email,
        company_name=user.company.name,
        role=user.role.name,
        expires_at=activation.expires_at,
    )


def activate_employee_account(
    db: Session,
    *,
    raw_token: str,
    password: str,
    ip_address: str,
    user_agent: str | None,
) -> tuple[str, str]:
    """Consume a single-use activation token, set Argon2id password, and activate account."""
    try:
        validate_password_strength(password)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    now = utc_now()
    activation, user = _lookup_activation_for_user(
        db, raw_token=raw_token, lock_row=True
    )

    user.password_hash = hash_password(password)
    user.status = "ACTIVE"
    user.is_active = True
    user.token_version += 1
    activation.used_at = now
    _invalidate_pending_activation_tokens(db, user_id=user.id, now=now)

    record_audit_log(
        db,
        company_id=user.company_id,
        actor_user_id=user.id,
        actor_role=user.role.name,
        action="EMPLOYEE_ACTIVATED",
        resource_type="user",
        resource_id=str(user.id),
        ip_address=ip_address,
        user_agent=user_agent,
    )
    db.commit()
    return user.email, user.role.name


def create_employee(
    db: Session,
    *,
    admin_user: User,
    payload: EmployeeCreateRequest,
    ip_address: str,
    user_agent: str | None,
    settings: Settings,
) -> EmployeeCreateResponse:
    """Create a pending employee scoped strictly to the admin's company."""
    normalized_email = normalize_email(str(payload.email))
    if db.scalar(select(User.id).where(User.email == normalized_email)) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    if payload.employee_code:
        existing_code = db.scalar(
            select(EmployeeProfile.id).where(
                EmployeeProfile.company_id == admin_user.company_id,
                EmployeeProfile.employee_code == payload.employee_code.strip(),
            )
        )
        if existing_code is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Employee code already exists in your company.",
            )

    role = ensure_role(db, payload.role)
    unusable_password_hash = hash_password(secrets.token_urlsafe(48))

    new_user = User(
        company_id=admin_user.company_id,
        role_id=role.id,
        email=normalized_email,
        password_hash=unusable_password_hash,
        status="PENDING_ACTIVATION",
        is_active=False,
        token_version=1,
    )
    db.add(new_user)
    db.flush()

    profile = EmployeeProfile(
        company_id=admin_user.company_id,
        user_id=new_user.id,
        full_name=payload.full_name.strip(),
        phone=payload.phone.strip() if payload.phone else None,
        employee_code=payload.employee_code.strip() if payload.employee_code else None,
        designation=payload.designation.strip() if payload.designation else None,
    )
    db.add(profile)

    raw_activation_token = generate_opaque_token(36)
    expires_at = utc_now() + timedelta(hours=settings.activation_token_expire_hours)
    activation_row = AccountActivationToken(
        company_id=admin_user.company_id,
        user_id=new_user.id,
        token_hash=hash_token(raw_activation_token),
        expires_at=expires_at,
        created_by_user_id=admin_user.id,
    )
    db.add(activation_row)

    record_audit_log(
        db,
        company_id=admin_user.company_id,
        actor_user_id=admin_user.id,
        actor_role=admin_user.role.name,
        action="EMPLOYEE_CREATED",
        resource_type="user",
        resource_id=str(new_user.id),
        ip_address=ip_address,
        user_agent=user_agent,
        details={"email": normalized_email, "assigned_role": role.name},
    )
    db.commit()
    db.refresh(new_user)
    db.refresh(profile)
    new_user.role = role
    new_user.profile = profile

    base_item = serialize_employee_item(new_user)
    return EmployeeCreateResponse(
        **base_item.model_dump(),
        activation_expires_at=expires_at,
        activation_token=(
            raw_activation_token if settings.app_env != "production" else None
        ),
    )


def list_company_employees(
    db: Session,
    *,
    admin_user: User,
    status_filter: str | None = None,
    role_filter: str | None = None,
) -> list[EmployeeItemResponse]:
    """List employees belonging strictly to the authenticated admin's company."""
    stmt = (
        select(User)
        .options(joinedload(User.role), joinedload(User.profile))
        .where(User.company_id == admin_user.company_id)
        .order_by(User.created_at.desc())
    )
    if status_filter:
        stmt = stmt.where(User.status == status_filter)
    if role_filter:
        stmt = stmt.where(User.role.has(Role.name == role_filter))

    users = db.scalars(stmt).all()
    return [serialize_employee_item(u) for u in users]


def update_employee_status(
    db: Session,
    *,
    admin_user: User,
    employee_id: uuid.UUID,
    payload: EmployeeStatusUpdateRequest,
    ip_address: str,
    user_agent: str | None,
) -> EmployeeItemResponse:
    """Activate or disable an employee strictly within the admin's company."""
    if employee_id == admin_user.id and payload.status == "DISABLED":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Administrators cannot disable their own active account.",
        )

    target_user = db.scalar(
        select(User)
        .options(joinedload(User.role), joinedload(User.profile))
        .where(
            User.id == employee_id,
            User.company_id == admin_user.company_id,
        )
    )
    if target_user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Employee not found in your company.",
        )

    previous_status = target_user.status
    if previous_status == "PENDING_ACTIVATION" and payload.status == "ACTIVE":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Pending employees must activate their account and set a password using an activation link.",
        )

    if (
        payload.status == "DISABLED"
        and target_user.role.name == "ADMIN"
        and target_user.status == "ACTIVE"
        and target_user.is_active
    ):
        active_admin_count = (
            db.scalar(
                select(func.count(User.id))
                .join(Role, Role.id == User.role_id)
                .where(
                    User.company_id == admin_user.company_id,
                    User.status == "ACTIVE",
                    User.is_active.is_(True),
                    Role.name == "ADMIN",
                )
            )
            or 0
        )
        if active_admin_count <= 1:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot disable the last active administrator in your organization.",
            )

    now = utc_now()
    target_user.status = payload.status
    target_user.is_active = payload.status == "ACTIVE"

    if payload.status == "DISABLED":
        target_user.token_version += 1
        _invalidate_pending_activation_tokens(db, user_id=target_user.id, now=now)
        db.execute(
            update(RefreshToken)
            .where(
                RefreshToken.user_id == target_user.id,
                RefreshToken.company_id == admin_user.company_id,
                RefreshToken.revoked_at.is_(None),
            )
            .values(revoked_at=now)
        )

    record_audit_log(
        db,
        company_id=admin_user.company_id,
        actor_user_id=admin_user.id,
        actor_role=admin_user.role.name,
        action="EMPLOYEE_STATUS_UPDATED",
        resource_type="user",
        resource_id=str(target_user.id),
        ip_address=ip_address,
        user_agent=user_agent,
        details={"previous_status": previous_status, "new_status": payload.status},
    )
    db.commit()
    db.refresh(target_user)
    return serialize_employee_item(target_user)


def regenerate_employee_activation_token(
    db: Session,
    *,
    admin_user: User,
    employee_id: uuid.UUID,
    ip_address: str,
    user_agent: str | None,
    settings: Settings,
) -> ActivationTokenIssueResponse:
    """Revoke prior unused tokens and issue a fresh single-use token for a pending employee."""
    target_user = db.scalar(
        select(User)
        .options(joinedload(User.role))
        .where(
            User.id == employee_id,
            User.company_id == admin_user.company_id,
        )
    )
    if target_user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Employee not found in your company.",
        )
    if target_user.status != "PENDING_ACTIVATION":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Activation links can only be regenerated for pending employees.",
        )

    now = utc_now()
    _invalidate_pending_activation_tokens(db, user_id=target_user.id, now=now)

    raw_activation_token = generate_opaque_token(36)
    expires_at = now + timedelta(hours=settings.activation_token_expire_hours)
    db.add(
        AccountActivationToken(
            company_id=admin_user.company_id,
            user_id=target_user.id,
            token_hash=hash_token(raw_activation_token),
            expires_at=expires_at,
            created_by_user_id=admin_user.id,
        )
    )
    record_audit_log(
        db,
        company_id=admin_user.company_id,
        actor_user_id=admin_user.id,
        actor_role=admin_user.role.name,
        action="EMPLOYEE_ACTIVATION_REGENERATED",
        resource_type="user",
        resource_id=str(target_user.id),
        ip_address=ip_address,
        user_agent=user_agent,
        details={"expires_at": expires_at.isoformat()},
    )
    db.commit()

    return ActivationTokenIssueResponse(
        employee_id=target_user.id,
        email=target_user.email,
        status=target_user.status,
        activation_expires_at=expires_at,
        activation_token=(
            raw_activation_token if settings.app_env != "production" else None
        ),
    )


def revoke_employee_activation_tokens(
    db: Session,
    *,
    admin_user: User,
    employee_id: uuid.UUID,
    ip_address: str,
    user_agent: str | None,
) -> None:
    """Revoke all unused activation tokens for a pending employee without disabling permanently."""
    target_user = db.scalar(
        select(User).where(
            User.id == employee_id,
            User.company_id == admin_user.company_id,
        )
    )
    if target_user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Employee not found in your company.",
        )
    if target_user.status != "PENDING_ACTIVATION":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Activation tokens can only be revoked for pending employees.",
        )

    now = utc_now()
    revoked_count = _invalidate_pending_activation_tokens(
        db, user_id=target_user.id, now=now
    )
    record_audit_log(
        db,
        company_id=admin_user.company_id,
        actor_user_id=admin_user.id,
        actor_role=admin_user.role.name,
        action="EMPLOYEE_ACTIVATION_REVOKED",
        resource_type="user",
        resource_id=str(target_user.id),
        ip_address=ip_address,
        user_agent=user_agent,
        details={"revoked_token_count": revoked_count},
    )
    db.commit()


def update_employee_phone(
    db: Session,
    *,
    admin_user: User,
    employee_id: uuid.UUID,
    payload: EmployeePhoneUpdateRequest,
    ip_address: str,
    user_agent: str | None,
) -> EmployeeItemResponse:
    """Update and validate an employee's registered cellular phone number."""
    from app.modules.calling.network import normalize_phone_e164

    target_user = db.scalar(
        select(User)
        .options(joinedload(User.role), joinedload(User.profile))
        .where(
            User.id == employee_id,
            User.company_id == admin_user.company_id,
        )
    )
    if target_user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Employee not found in your company.",
        )

    normalized_phone: str | None = None
    if payload.phone and payload.phone.strip():
        normalized_phone = normalize_phone_e164(
            payload.phone, field_label="Employee mobile"
        )

    if target_user.profile is None:
        target_user.profile = EmployeeProfile(
            company_id=admin_user.company_id,
            user_id=target_user.id,
            full_name=target_user.email.split("@")[0],
            phone=normalized_phone,
        )
        db.add(target_user.profile)
    else:
        target_user.profile.phone = normalized_phone

    record_audit_log(
        db,
        company_id=admin_user.company_id,
        actor_user_id=admin_user.id,
        actor_role=admin_user.role.name,
        action="EMPLOYEE_PHONE_UPDATED",
        resource_type="user",
        resource_id=str(target_user.id),
        ip_address=ip_address,
        user_agent=user_agent,
        details={"has_phone": normalized_phone is not None},
    )
    db.commit()
    db.refresh(target_user)
    return serialize_employee_item(target_user)
