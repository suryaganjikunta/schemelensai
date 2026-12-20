"""FastAPI dependencies for authentication, role-based authorization, and rate limiting."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, settings as default_settings
from app.core.database import get_db
from app.models import User, UserRole
from app.security.audit import record_security_audit
from app.security.rate_limit import InMemoryRateLimiter, extract_client_ip
from app.security.tokens import TokenError, TokenPayload, decode_access_token


def get_app_settings(request: Request) -> Settings:
    configured = getattr(request.app.state, "settings", None)
    return configured if isinstance(configured, Settings) else default_settings


def get_rate_limiter(request: Request) -> InMemoryRateLimiter:
    limiter = getattr(request.app.state, "rate_limiter", None)
    if not isinstance(limiter, InMemoryRateLimiter):
        limiter = InMemoryRateLimiter()
        request.app.state.rate_limiter = limiter
    return limiter


def enforce_rate_limit(
    request: Request,
    *,
    bucket: str,
    limit: int,
    window_seconds: int,
    subject_key: str | None = None,
) -> None:
    limiter = get_rate_limiter(request)
    ip = extract_client_ip(request)
    full_key = f"{bucket}:{ip}:{subject_key}" if subject_key else f"{bucket}:{ip}"
    allowed, retry_after = limiter.check(full_key, limit=limit, window_seconds=window_seconds)
    if not allowed:
        try:
            from app.core.database import get_session_factory

            factory = get_session_factory()
            if factory is not None:
                with factory() as audit_session:
                    record_security_audit(
                        audit_session,
                        action="RATE_LIMIT_EXCEEDED",
                        target_resource=f"{request.method} {request.url.path}",
                        success=False,
                        actor_role="ANONYMOUS",
                        metadata={"bucket": bucket[:64], "retry_after": retry_after},
                        commit=True,
                    )
        except Exception:
            pass
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded. Please wait before retrying.",
            headers={"Retry-After": str(retry_after), "Cache-Control": "no-store"},
        )


def enforce_auth_rate_limit(
    request: Request,
    app_settings: Annotated[Settings, Depends(get_app_settings)],
) -> None:
    enforce_rate_limit(
        request,
        bucket=f"auth:{request.url.path}",
        limit=app_settings.auth_login_rate_limit,
        window_seconds=app_settings.auth_rate_limit_window_seconds,
    )


def enforce_protected_rate_limit(
    request: Request,
    app_settings: Annotated[Settings, Depends(get_app_settings)],
) -> None:
    enforce_rate_limit(
        request,
        bucket=f"protected:{request.url.path}",
        limit=app_settings.api_protected_rate_limit,
        window_seconds=app_settings.auth_rate_limit_window_seconds,
    )


def enforce_verify_rate_limit(
    request: Request,
    app_settings: Annotated[Settings, Depends(get_app_settings)],
) -> None:
    enforce_rate_limit(
        request,
        bucket=f"verify:{request.url.path}",
        limit=app_settings.verify_rate_limit,
        window_seconds=app_settings.auth_rate_limit_window_seconds,
    )


def _extract_bearer_token(request: Request) -> str:
    auth_header = request.headers.get("Authorization")
    if not auth_header:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
            headers={"WWW-Authenticate": "Bearer", "Cache-Control": "no-store"},
        )
    parts = auth_header.split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1].strip():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication scheme",
            headers={"WWW-Authenticate": "Bearer", "Cache-Control": "no-store"},
        )
    return parts[1].strip()


def get_current_token_and_user(
    request: Request,
    session: Annotated[Session, Depends(get_db)],
    app_settings: Annotated[Settings, Depends(get_app_settings)],
) -> tuple[TokenPayload, User]:
    token = _extract_bearer_token(request)
    try:
        token_payload = decode_access_token(token, app_settings=app_settings, session=session)
    except TokenError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token",
            headers={"WWW-Authenticate": "Bearer", "Cache-Control": "no-store"},
        )

    user_uuid = uuid.UUID(token_payload.sub)
    user = session.scalar(select(User).where(User.id == user_uuid))
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Account is unavailable or inactive",
            headers={"WWW-Authenticate": "Bearer", "Cache-Control": "no-store"},
        )

    return token_payload, user


def get_current_user(
    auth_context: Annotated[tuple[TokenPayload, User], Depends(get_current_token_and_user)],
) -> User:
    return auth_context[1]


def require_role(*allowed_roles: UserRole):
    def _role_guard(
        request: Request,
        session: Annotated[Session, Depends(get_db)],
        current_user: Annotated[User, Depends(get_current_user)],
    ) -> User:
        if current_user.role not in allowed_roles:
            record_security_audit(
                session,
                action="AUTHZ_FORBIDDEN",
                target_resource=f"{request.method} {request.url.path}",
                success=False,
                actor_id=current_user.id,
                actor_role=current_user.role.value,
                metadata={
                    "required_roles": [r.value for r in allowed_roles],
                    "reason": "insufficient_role",
                },
                commit=True,
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to access this resource",
                headers={"Cache-Control": "no-store"},
            )
        return current_user

    return _role_guard


require_admin = require_role(UserRole.ADMIN)
