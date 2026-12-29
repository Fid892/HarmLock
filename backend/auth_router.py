import os
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

if __package__:
    from .database import get_db
    from .models import User, UserSession
    from .schemas import (
        AuthResponse,
        ForgotPasswordRequest,
        ForgotPasswordResponse,
        LoginRequest,
        MessageResponse,
        RegisterRequest,
        UserResponse,
    )
    from .security import (
        SESSION_COOKIE_NAME,
        clear_session_cookie,
        compute_session_expiry,
        ensure_utc,
        generate_session_token,
        hash_password,
        hash_session_token,
        set_session_cookie,
        verify_password,
    )
else:
    from database import get_db
    from models import User, UserSession
    from schemas import (
        AuthResponse,
        ForgotPasswordRequest,
        ForgotPasswordResponse,
        LoginRequest,
        MessageResponse,
        RegisterRequest,
        UserResponse,
    )
    from security import (
        SESSION_COOKIE_NAME,
        clear_session_cookie,
        compute_session_expiry,
        ensure_utc,
        generate_session_token,
        hash_password,
        hash_session_token,
        set_session_cookie,
        verify_password,
    )

router = APIRouter(prefix="/api/auth", tags=["Auth"])

# Precomputed dummy Argon2id hash used when an email is not found during login
# to equalize verification timing and mitigate account enumeration.
_DUMMY_PASSWORD_HASH = hash_password("harmlock-dummy-timing-guard-not-a-real-password")


def is_email_delivery_configured() -> bool:
    return os.getenv("EMAIL_DELIVERY_CONFIGURED", "false").strip().lower() == "true"


def _compute_initials(full_name: str) -> str:
    parts = [part[0].upper() for part in full_name.split() if part]
    return "".join(parts[:2]) or "HL"


def _to_user_response(user: User) -> UserResponse:
    role = user.role if user.role in ("normal", "creator") else "normal"
    role_title = "YouTube Content Creator" if role == "creator" else "Normal User"
    return UserResponse(
        id=user.id,
        name=user.full_name,
        email=user.email,
        role=role,
        roleTitle=role_title,
        organization="HarmLock Account",
        avatarInitials=_compute_initials(user.full_name),
        created_at=ensure_utc(user.created_at),
    )


def _create_user_session(
    db: Session, response: Response, user: User, remember_me: bool
) -> UserSession:
    now = datetime.now(timezone.utc)
    db.execute(
        delete(UserSession).where(
            UserSession.user_id == user.id,
            UserSession.expires_at < now,
        )
    )

    raw_token = generate_session_token()
    session_row = UserSession(
        user_id=user.id,
        token_hash=hash_session_token(raw_token),
        remember_me=remember_me,
        expires_at=compute_session_expiry(remember_me),
        created_at=now,
        last_seen_at=now,
    )
    db.add(session_row)
    db.commit()
    db.refresh(session_row)

    set_session_cookie(response, raw_token, remember_me=remember_me)
    return session_row


def get_current_session_user(
    request: Request, response: Response, db: Session = Depends(get_db)
) -> tuple[User, UserSession]:
    raw_token = request.cookies.get(SESSION_COOKIE_NAME)
    if not raw_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated. Please sign in.",
        )

    token_digest = hash_session_token(raw_token)
    session_row = db.execute(
        select(UserSession).where(UserSession.token_hash == token_digest)
    ).scalar_one_or_none()

    if session_row is None:
        clear_session_cookie(response)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session is invalid or has been signed out. Please sign in again.",
        )

    now = datetime.now(timezone.utc)
    if ensure_utc(session_row.expires_at) <= now:
        db.delete(session_row)
        db.commit()
        clear_session_cookie(response)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Your session has expired. Please sign in again.",
        )

    user = db.get(User, session_row.user_id)
    if user is None or not user.is_active:
        db.delete(session_row)
        db.commit()
        clear_session_cookie(response)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Account is no longer active. Please contact support.",
        )

    session_row.last_seen_at = now
    db.commit()
    return user, session_row


@router.post(
    "/register",
    response_model=AuthResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new user account",
)
def register_user(
    payload: RegisterRequest,
    response: Response,
    db: Session = Depends(get_db),
):
    existing = db.execute(
        select(User).where(User.email == payload.email)
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists. Please log in instead.",
        )

    user = User(
        full_name=payload.full_name,
        email=payload.email,
        password_hash=hash_password(payload.password),
        role=payload.role,
        is_active=True,
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists. Please log in instead.",
        ) from exc

    db.refresh(user)
    _create_user_session(db, response, user, remember_me=False)

    return AuthResponse(
        user=_to_user_response(user),
        message="Account created and signed in successfully.",
    )


@router.post(
    "/login",
    response_model=AuthResponse,
    summary="Log in with email and password",
)
def login_user(
    payload: LoginRequest,
    response: Response,
    db: Session = Depends(get_db),
):
    user = db.execute(
        select(User).where(User.email == payload.email)
    ).scalar_one_or_none()

    if user is None:
        # Equalize response timing with a real Argon2id verify before rejecting.
        verify_password(payload.password, _DUMMY_PASSWORD_HASH)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password. Please check your credentials or sign up if you do not have an account.",
        )

    if not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password. Please check your credentials or sign up if you do not have an account.",
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account has been disabled.",
        )

    _create_user_session(db, response, user, remember_me=payload.remember_me)

    return AuthResponse(
        user=_to_user_response(user),
        message="Signed in successfully.",
    )


@router.get(
    "/me",
    response_model=AuthResponse,
    summary="Get the currently authenticated user",
)
def get_current_user(
    auth: tuple[User, UserSession] = Depends(get_current_session_user),
):
    user, _session_row = auth
    return AuthResponse(
        user=_to_user_response(user),
        message="Authenticated session is active.",
    )


@router.post(
    "/logout",
    response_model=MessageResponse,
    summary="Log out and revoke the active session",
)
def logout_user(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    raw_token = request.cookies.get(SESSION_COOKIE_NAME)
    if raw_token:
        token_digest = hash_session_token(raw_token)
        db.execute(delete(UserSession).where(UserSession.token_hash == token_digest))
        db.commit()

    clear_session_cookie(response)
    return MessageResponse(message="Signed out successfully.")


@router.post(
    "/forgot-password",
    response_model=ForgotPasswordResponse,
    status_code=status.HTTP_501_NOT_IMPLEMENTED,
    summary="Request password reset (email delivery not configured)",
)
def forgot_password(_payload: ForgotPasswordRequest, response: Response):
    if not is_email_delivery_configured():
        response.status_code = status.HTTP_501_NOT_IMPLEMENTED
        return ForgotPasswordResponse(
            email_configured=False,
            message=(
                "Password reset email delivery is not configured on this server. "
                "No reset email was sent."
            ),
        )

    response.status_code = status.HTTP_501_NOT_IMPLEMENTED
    return ForgotPasswordResponse(
        email_configured=False,
        message=(
            "Email delivery provider integration is not implemented yet. "
            "No reset email was sent."
        ),
    )
