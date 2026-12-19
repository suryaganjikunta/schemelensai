"""Citizen registration and user authentication service."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models import User, UserRole
from app.schemas.api import (
    AuthTokenResponse,
    UserLoginRequest,
    UserProfileResponse,
    UserRegisterRequest,
)
from app.security.passwords import DUMMY_PASSWORD_HASH, hash_password, verify_password
from app.security.tokens import create_access_token


class DuplicateAccountError(ValueError):
    """Raised when username or email already exists."""


class InvalidCredentialsError(ValueError):
    """Raised when login credentials are incorrect or account is inactive."""


def to_user_profile(user: User) -> UserProfileResponse:
    return UserProfileResponse(
        id=user.id,
        username=user.username,
        email=user.email,
        full_name=user.full_name,
        role=user.role,
        is_active=user.is_active,
        last_login_at=user.last_login_at,
        created_at=user.created_at,
    )


def register_citizen_user(session: Session, payload: UserRegisterRequest) -> UserProfileResponse:
    """Create a new active CITIZEN account safely (never allows self-assigned ADMIN role)."""
    existing = session.scalar(
        select(User).where(or_(User.username == payload.username, User.email == payload.email))
    )
    if existing is not None:
        if existing.username == payload.username:
            raise DuplicateAccountError("An account with that username already exists.")
        raise DuplicateAccountError("An account with that email address already exists.")

    user = User(
        username=payload.username,
        email=payload.email,
        full_name=payload.full_name,
        password_hash=hash_password(payload.password),
        role=UserRole.CITIZEN,
        is_active=True,
    )
    session.add(user)
    session.commit()
    session.refresh(user)
    return to_user_profile(user)


def authenticate_user(
    session: Session,
    payload: UserLoginRequest,
    *,
    app_settings: Settings,
) -> AuthTokenResponse:
    """Verify user credentials and issue a signed JWT without leaking failure cause."""
    user = session.scalar(
        select(User).where(
            or_(User.username == payload.identifier, User.email == payload.identifier)
        )
    )
    stored_hash = user.password_hash if user is not None else DUMMY_PASSWORD_HASH
    password_ok = verify_password(payload.password, stored_hash)

    if user is None or not password_ok or not user.is_active:
        raise InvalidCredentialsError("Invalid username/email or password.")

    user.last_login_at = datetime.now(timezone.utc)
    session.commit()
    session.refresh(user)

    token, expires_in = create_access_token(
        user_id=user.id,
        username=user.username,
        role=user.role,
        app_settings=app_settings,
    )
    return AuthTokenResponse(
        access_token=token,
        expires_in=expires_in,
        user=to_user_profile(user),
    )
