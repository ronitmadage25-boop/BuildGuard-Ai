"""Cryptographic helpers for Argon2id password hashing, SHA-256 tokens, and JWT."""

from __future__ import annotations

import hashlib
import re
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from app.core.config import Settings

_PASSWORD_HASHER = PasswordHasher(
    time_cost=3,
    memory_cost=65536,
    parallelism=4,
    hash_len=32,
    salt_len=16,
)
# Dummy Argon2id hash generated once at import so unknown-email login checks run Argon2id too.
_DUMMY_ARGON2_HASH = _PASSWORD_HASHER.hash(secrets.token_urlsafe(32))


def validate_password_strength(password: str) -> None:
    """Enforce baseline commercial password complexity rules."""
    if len(password) < 10:
        raise ValueError("Password must be at least 10 characters long.")
    if len(password) > 128:
        raise ValueError("Password must not exceed 128 characters.")
    if not re.search(r"[A-Z]", password):
        raise ValueError("Password must include at least one uppercase letter.")
    if not re.search(r"[a-z]", password):
        raise ValueError("Password must include at least one lowercase letter.")
    if not re.search(r"\d", password):
        raise ValueError("Password must include at least one digit.")


def hash_password(password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    return _PASSWORD_HASHER.hash(password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plaintext password against an Argon2id hash."""
    try:
        return _PASSWORD_HASHER.verify(password_hash, plain_password)
    except (VerifyMismatchError, InvalidHashError, VerificationError):
        return False


def verify_dummy_password(plain_password: str) -> None:
    """Run constant-work Argon2id verification when user email does not exist."""
    verify_password(plain_password, _DUMMY_ARGON2_HASH)


def needs_password_rehash(password_hash: str) -> bool:
    """Return True if stored Argon2id parameters are outdated."""
    return _PASSWORD_HASHER.check_needs_rehash(password_hash)


def generate_opaque_token(num_bytes: int = 48) -> str:
    """Generate a high-entropy URL-safe opaque token."""
    return secrets.token_urlsafe(num_bytes)


def hash_token(raw_token: str) -> str:
    """Return SHA-256 hex digest for storing opaque tokens safely."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def _require_jwt_secret(settings: Settings) -> str:
    if not settings.jwt_secret_key or settings.jwt_secret_key.startswith("CHANGE_ME"):
        raise RuntimeError(
            "JWT_SECRET_KEY is not securely configured in backend/.env."
        )
    return settings.jwt_secret_key


def create_access_token(
    *,
    user_id: uuid.UUID,
    company_id: uuid.UUID,
    role: str,
    token_version: int,
    settings: Settings,
    expires_delta: timedelta | None = None,
) -> tuple[str, int]:
    """Sign a short-lived JWT access token containing verified tenant and role claims."""
    secret = _require_jwt_secret(settings)
    now = datetime.now(timezone.utc)
    ttl = expires_delta or timedelta(minutes=settings.access_token_expire_minutes)
    exp = now + ttl
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "company_id": str(company_id),
        "role": role,
        "tv": token_version,
        "type": "access",
        "jti": str(uuid.uuid4()),
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
    }
    encoded = jwt.encode(payload, secret, algorithm=settings.jwt_algorithm)
    return encoded, max(int(ttl.total_seconds()), 0)


def decode_access_token(token: str, settings: Settings) -> dict[str, Any]:
    """Decode and validate a JWT access token."""
    secret = _require_jwt_secret(settings)
    payload = jwt.decode(
        token,
        secret,
        algorithms=[settings.jwt_algorithm],
        options={"require": ["sub", "company_id", "role", "tv", "type", "exp", "iat"]},
    )
    if payload.get("type") != "access":
        raise jwt.InvalidTokenError("Invalid token type.")
    return payload
