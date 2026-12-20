"""Authentication endpoints for citizen registration, login, session info, and logout."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.database import get_db
from app.core.responses import envelope
from app.models import User
from app.schemas.api import (
    AuthLogoutResponse,
    AuthTokenResponse,
    UserLoginRequest,
    UserProfileResponse,
    UserProfileUpdateRequest,
    UserRegisterRequest,
)
from app.security import (
    TokenPayload,
    enforce_auth_rate_limit,
    enforce_protected_rate_limit,
    enforce_rate_limit,
    get_app_settings,
    get_current_token_and_user,
    get_current_user,
    record_security_audit,
    revoke_token,
)
from app.services.auth_service import (
    DuplicateAccountError,
    InvalidCredentialsError,
    authenticate_user,
    register_citizen_user,
    to_user_profile,
    update_user_profile,
)

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post(
    "/register",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_auth_rate_limit)],
)
def register(
    payload: UserRegisterRequest,
    response: Response,
    session: Annotated[Session, Depends(get_db)],
) -> dict[str, object]:
    response.headers["Cache-Control"] = "no-store"
    try:
        user: UserProfileResponse = register_citizen_user(session, payload)
    except DuplicateAccountError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    return envelope(user.model_dump(mode="json"))


@router.post(
    "/login",
    dependencies=[Depends(enforce_auth_rate_limit)],
)
def login(
    payload: UserLoginRequest,
    request: Request,
    response: Response,
    session: Annotated[Session, Depends(get_db)],
    app_settings: Annotated[Settings, Depends(get_app_settings)],
) -> dict[str, object]:
    response.headers["Cache-Control"] = "no-store"
    # Secondary brute-force bucket keyed by target identifier as well as client IP.
    enforce_rate_limit(
        request,
        bucket="auth_login_identifier",
        limit=app_settings.auth_login_rate_limit,
        window_seconds=app_settings.auth_rate_limit_window_seconds,
        subject_key=payload.identifier,
    )
    try:
        token_data: AuthTokenResponse = authenticate_user(
            session,
            payload,
            app_settings=app_settings,
        )
    except InvalidCredentialsError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
            headers={"WWW-Authenticate": "Bearer", "Cache-Control": "no-store"},
        ) from exc
    return envelope(token_data.model_dump(mode="json"))


@router.get(
    "/me",
    dependencies=[Depends(enforce_protected_rate_limit)],
)
def get_me(
    response: Response,
    current_user: Annotated[User, Depends(get_current_user)],
) -> dict[str, object]:
    response.headers["Cache-Control"] = "no-store"
    return envelope(to_user_profile(current_user).model_dump(mode="json"))


@router.patch(
    "/me",
    dependencies=[Depends(enforce_protected_rate_limit)],
)
def patch_me(
    payload: UserProfileUpdateRequest,
    response: Response,
    session: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> dict[str, object]:
    response.headers["Cache-Control"] = "no-store"
    return envelope(update_user_profile(session, current_user, payload).model_dump(mode="json"))


@router.post(
    "/logout",
    dependencies=[Depends(enforce_protected_rate_limit)],
)
def logout(
    response: Response,
    session: Annotated[Session, Depends(get_db)],
    auth_context: Annotated[tuple[TokenPayload, User], Depends(get_current_token_and_user)],
) -> dict[str, object]:
    response.headers["Cache-Control"] = "no-store"
    token_payload, user = auth_context
    revoke_token(token_payload.jti, token_payload.exp, session=session)
    record_security_audit(
        session,
        action="AUTH_LOGOUT",
        target_resource=f"user:{user.id}",
        success=True,
        actor_id=user.id,
        actor_role=user.role.value,
        metadata={"revoked": True},
        commit=True,
    )
    return envelope(
        AuthLogoutResponse(revoked=True, message="Signed out and token revoked cleanly.").model_dump(
            mode="json"
        )
    )
