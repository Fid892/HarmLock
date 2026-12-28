import hashlib
import os
import secrets
from datetime import datetime, timedelta, timezone

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from fastapi import Response

# Argon2id password hasher (recommended by OWASP for password storage)
_password_hasher = PasswordHasher()

SESSION_COOKIE_NAME = os.getenv("SESSION_COOKIE_NAME", "harmlock_session")
SESSION_COOKIE_SECURE = os.getenv("SESSION_COOKIE_SECURE", "false").strip().lower() == "true"
SESSION_COOKIE_SAMESITE = os.getenv("SESSION_COOKIE_SAMESITE", "lax").strip().lower()
SESSION_DURATION_HOURS = int(os.getenv("SESSION_DURATION_HOURS", "24"))
REMEMBER_ME_DAYS = int(os.getenv("REMEMBER_ME_DAYS", "30"))


def hash_password(plain_password: str) -> str:
    """Hash a plain-text password using Argon2id."""
    return _password_hasher.hash(plain_password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plain-text password against a stored Argon2id hash."""
    try:
        return _password_hasher.verify(password_hash, plain_password)
    except (VerifyMismatchError, InvalidHashError, VerificationError):
        return False


def generate_session_token() -> str:
    """Generate a cryptographically secure random opaque session token."""
    return secrets.token_urlsafe(32)


def hash_session_token(token: str) -> str:
    """Hash a raw session token with SHA-256 before storing or querying in DB."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def ensure_utc(dt: datetime) -> datetime:
    """Normalize naive datetimes returned by SQLite into timezone-aware UTC."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def compute_session_expiry(remember_me: bool) -> datetime:
    now = datetime.now(timezone.utc)
    if remember_me:
        return now + timedelta(days=REMEMBER_ME_DAYS)
    return now + timedelta(hours=SESSION_DURATION_HOURS)


def set_session_cookie(response: Response, token: str, remember_me: bool) -> None:
    """Attach the HTTP-only session cookie to the outgoing response."""
    max_age = (
        REMEMBER_ME_DAYS * 24 * 60 * 60
        if remember_me
        else SESSION_DURATION_HOURS * 60 * 60
    )
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        httponly=True,
        secure=SESSION_COOKIE_SECURE,
        samesite=SESSION_COOKIE_SAMESITE,
        max_age=max_age,
        path="/",
    )


def clear_session_cookie(response: Response) -> None:
    """Remove the HTTP-only session cookie from the browser."""
    response.delete_cookie(
        key=SESSION_COOKIE_NAME,
        httponly=True,
        secure=SESSION_COOKIE_SECURE,
        samesite=SESSION_COOKIE_SAMESITE,
        path="/",
    )
