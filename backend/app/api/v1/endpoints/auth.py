"""Versioned authentication API endpoints with HttpOnly web cookies and CSRF guard."""

from __future__ import annotations

import secrets

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request, Response, status
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.config import Settings, get_settings
from app.core.security import hash_token
from app.db.session import get_db
from app.modules.identity import service
from app.modules.identity.dependencies import (
    bearer_scheme,
    get_client_ip,
    get_current_active_user,
    get_user_agent,
)
from app.modules.identity.models import RefreshToken, User
from app.modules.identity.schemas import (
    ActivateAccountRequest,
    ActivationResponse,
    ActivationTokenValidateResponse,
    AuthenticatedUserResponse,
    ChangePasswordRequest,
    LoginRequest,
    LogoutRequest,
    MessageResponse,
    RefreshRequest,
    TokenResponse,
)

router = APIRouter(prefix="/auth", tags=["auth"])

REFRESH_COOKIE_NAME = "bg_refresh_token"
CSRF_COOKIE_NAME = "bg_csrf_token"
CSRF_HEADER_NAME = "X-CSRF-Token"
REFRESH_COOKIE_PATH = "/api/v1/auth"


def _set_web_auth_cookies(
    response: Response,
    *,
    refresh_token: str,
    settings: Settings,
) -> None:
    is_prod = settings.app_env == "production"
    max_age = settings.refresh_token_expire_days * 86400
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=refresh_token,
        max_age=max_age,
        httponly=True,
        secure=is_prod,
        samesite="lax",
        path=REFRESH_COOKIE_PATH,
    )
    response.set_cookie(
        key=CSRF_COOKIE_NAME,
        value=secrets.token_urlsafe(32),
        max_age=max_age,
        httponly=False,
        secure=is_prod,
        samesite="lax",
        path="/",
    )


def _clear_web_auth_cookies(response: Response, *, settings: Settings) -> None:
    is_prod = settings.app_env == "production"
    response.delete_cookie(
        key=REFRESH_COOKIE_NAME,
        path=REFRESH_COOKIE_PATH,
        httponly=True,
        secure=is_prod,
        samesite="lax",
    )
    response.delete_cookie(
        key=CSRF_COOKIE_NAME,
        path="/",
        httponly=False,
        secure=is_prod,
        samesite="lax",
    )


def _verify_csrf_double_submit(request: Request) -> None:
    csrf_cookie = request.cookies.get(CSRF_COOKIE_NAME)
    csrf_header = request.headers.get(CSRF_HEADER_NAME)
    if (
        not csrf_cookie
        or not csrf_header
        or not secrets.compare_digest(csrf_cookie, csrf_header)
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="CSRF token missing or invalid.",
        )


@router.post("/login", response_model=TokenResponse)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> TokenResponse:
    """Authenticate an active employee with email and password."""
    token_response = service.authenticate_user(
        db,
        email=str(payload.email),
        password=payload.password,
        ip_address=get_client_ip(request),
        user_agent=get_user_agent(request),
        settings=settings,
        client_type=payload.client_type,
    )
    if payload.client_type == "WEB_ADMIN" and token_response.refresh_token:
        _set_web_auth_cookies(
            response,
            refresh_token=token_response.refresh_token,
            settings=settings,
        )
        return token_response.model_copy(update={"refresh_token": None})
    return token_response


@router.post("/refresh", response_model=TokenResponse)
def refresh(
    request: Request,
    response: Response,
    payload: RefreshRequest | None = Body(default=None),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> TokenResponse:
    """Rotate a valid refresh token (JSON body for mobile or HttpOnly cookie + CSRF for web)."""
    if payload and payload.refresh_token:
        return service.refresh_session(
            db,
            raw_refresh_token=payload.refresh_token,
            ip_address=get_client_ip(request),
            user_agent=get_user_agent(request),
            settings=settings,
        )

    cookie_refresh = request.cookies.get(REFRESH_COOKIE_NAME)
    if not cookie_refresh:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token was not provided.",
        )

    _verify_csrf_double_submit(request)
    try:
        token_response = service.refresh_session(
            db,
            raw_refresh_token=cookie_refresh,
            ip_address=get_client_ip(request),
            user_agent=get_user_agent(request),
            settings=settings,
        )
    except HTTPException:
        _clear_web_auth_cookies(response, settings=settings)
        raise

    if token_response.refresh_token:
        _set_web_auth_cookies(
            response,
            refresh_token=token_response.refresh_token,
            settings=settings,
        )
    return token_response.model_copy(update={"refresh_token": None})


@router.post("/logout", response_model=MessageResponse)
def logout(
    request: Request,
    response: Response,
    payload: LogoutRequest | None = Body(default=None),
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> MessageResponse:
    """Revoke refresh tokens and invalidate active access tokens."""
    cookie_refresh = request.cookies.get(REFRESH_COOKIE_NAME)
    revoke_all = payload.revoke_all if payload is not None else True
    body_refresh = payload.refresh_token if payload is not None else None

    if credentials is not None:
        if cookie_refresh:
            _verify_csrf_double_submit(request)
        current_user = get_current_active_user(
            credentials=credentials,
            db=db,
            settings=settings,
        )
        service.logout_session(
            db,
            current_user=current_user,
            raw_refresh_token=body_refresh or cookie_refresh,
            revoke_all=revoke_all,
            ip_address=get_client_ip(request),
            user_agent=get_user_agent(request),
        )
        if cookie_refresh:
            _clear_web_auth_cookies(response, settings=settings)
        return MessageResponse(message="Logged out successfully.")

    if cookie_refresh:
        _verify_csrf_double_submit(request)
        token_row = db.scalar(
            select(RefreshToken).where(
                RefreshToken.token_hash == hash_token(cookie_refresh)
            )
        )
        if token_row is not None:
            user = db.scalar(
                select(User)
                .options(joinedload(User.role))
                .where(User.id == token_row.user_id)
            )
            if user is not None:
                service.logout_session(
                    db,
                    current_user=user,
                    raw_refresh_token=cookie_refresh,
                    revoke_all=True,
                    ip_address=get_client_ip(request),
                    user_agent=get_user_agent(request),
                )
        _clear_web_auth_cookies(response, settings=settings)
        return MessageResponse(message="Logged out successfully.")

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authentication credentials were not provided.",
        headers={"WWW-Authenticate": "Bearer"},
    )


@router.get("/me", response_model=AuthenticatedUserResponse)
def get_me(
    current_user: User = Depends(get_current_active_user),
) -> AuthenticatedUserResponse:
    """Return the server-verified authenticated user, role, and company."""
    return service.serialize_authenticated_user(current_user)


@router.post("/change-password", response_model=MessageResponse)
def change_password(
    payload: ChangePasswordRequest,
    request: Request,
    response: Response,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> MessageResponse:
    """Change the authenticated user's password and revoke existing sessions."""
    service.change_user_password(
        db,
        current_user=current_user,
        current_password=payload.current_password,
        new_password=payload.new_password,
        ip_address=get_client_ip(request),
        user_agent=get_user_agent(request),
    )
    if request.cookies.get(REFRESH_COOKIE_NAME):
        _clear_web_auth_cookies(response, settings=settings)
    return MessageResponse(message="Password changed successfully. Please log in again.")


@router.get("/activate/validate", response_model=ActivationTokenValidateResponse)
def validate_activation_token(
    token: str = Query(..., min_length=16, max_length=512),
    db: Session = Depends(get_db),
) -> ActivationTokenValidateResponse:
    """Inspect whether an activation token is currently valid without consuming it."""
    return service.validate_activation_token(db, raw_token=token)


@router.post("/activate", response_model=ActivationResponse)
def activate_account(
    payload: ActivateAccountRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> ActivationResponse:
    """Activate an admin-created employee account using a single-use token."""
    email, role_name = service.activate_employee_account(
        db,
        raw_token=payload.token,
        password=payload.password,
        ip_address=get_client_ip(request),
        user_agent=get_user_agent(request),
    )
    return ActivationResponse(
        message="Account activated successfully.",
        email=email,
        role=role_name,
    )
