"""Password hashing, signed HttpOnly session cookies, and admin auth dependencies."""

from __future__ import annotations

import hashlib
import hmac
import secrets
from typing import Optional

from fastapi import Depends, HTTPException, Request, status
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models import Administrator

_PBKDF2_ITERATIONS = 260_000


def hash_password(password: str) -> str:
    """Hash a plaintext password using PBKDF2-HMAC-SHA256 with a random 16-byte salt."""
    salt = secrets.token_hex(16)
    derived = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt.encode("utf-8"), _PBKDF2_ITERATIONS
    ).hex()
    return f"pbkdf2_sha256${_PBKDF2_ITERATIONS}${salt}${derived}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Constant-time verification of a password against a stored PBKDF2 hash."""
    try:
        scheme, iter_str, salt, expected_hex = stored_hash.split("$", 3)
        if scheme != "pbkdf2_sha256":
            return False
        iterations = int(iter_str)
    except ValueError:
        return False
    derived_hex = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt.encode("utf-8"), iterations
    ).hex()
    return hmac.compare_digest(derived_hex, expected_hex)


def _serializer() -> URLSafeTimedSerializer:
    settings = get_settings()
    return URLSafeTimedSerializer(settings.secret_key, salt="bcs-admin-session-v1")


def create_session_token(admin_id: int, email: str) -> str:
    """Create a signed session payload containing admin ID, email, and CSRF token."""
    csrf_token = secrets.token_urlsafe(24)
    return _serializer().dumps({"aid": admin_id, "email": email, "csrf": csrf_token})


def decode_session_token(token: str) -> Optional[dict]:
    """Decode and validate a signed session token, returning None if invalid or expired."""
    settings = get_settings()
    try:
        data = _serializer().loads(token, max_age=settings.session_max_age_seconds)
        if isinstance(data, dict) and "aid" in data and "csrf" in data:
            return data
    except (BadSignature, SignatureExpired):
        return None
    return None


def get_current_admin_optional(
    request: Request, db: Session = Depends(get_db)
) -> Optional[Administrator]:
    """Return currently authenticated active admin or None."""
    settings = get_settings()
    token = request.cookies.get(settings.session_cookie_name)
    if not token:
        return None
    payload = decode_session_token(token)
    if not payload:
        return None
    admin = (
        db.query(Administrator)
        .filter(Administrator.id == payload["aid"], Administrator.is_active.is_(True))
        .first()
    )
    if not admin:
        return None
    request.state.csrf_token = payload["csrf"]
    return admin


def require_admin_api(
    request: Request,
    admin: Optional[Administrator] = Depends(get_current_admin_optional),
) -> Administrator:
    """Protect admin API endpoints and enforce CSRF header validation on state changes."""
    if not admin:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Administrator authentication required.",
        )
    if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
        expected_csrf = getattr(request.state, "csrf_token", "")
        provided_csrf = request.headers.get("X-CSRF-Token", "")
        if not expected_csrf or not hmac.compare_digest(expected_csrf, provided_csrf):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Invalid or missing CSRF token.",
            )
    return admin
