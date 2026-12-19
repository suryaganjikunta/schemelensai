"""Stdlib HS256 JWT token minting, verification, and server-side revocation."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import threading
import time
import uuid
from dataclasses import dataclass

from sqlalchemy import delete, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.enums import UserRole
from app.models.revoked_token import RevokedToken

_EPHEMERAL_DEV_SECRET = secrets.token_urlsafe(48)
_REVOKED_LOCK = threading.Lock()
_REVOKED_TOKENS: dict[str, int] = {}


class TokenError(ValueError):
    """Raised when an authentication token is missing, expired, malformed, or revoked."""


@dataclass(frozen=True)
class TokenPayload:
    sub: str
    username: str
    role: UserRole
    jti: str
    iat: int
    exp: int


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(encoded: str) -> bytes:
    padding = "=" * ((4 - (len(encoded) % 4)) % 4)
    try:
        return base64.urlsafe_b64decode((encoded + padding).encode("ascii"))
    except (ValueError, TypeError) as exc:
        raise TokenError("Malformed token encoding") from exc


def resolve_signing_secret(app_settings: Settings) -> bytes:
    """Resolve JWT signing secret cleanly without hardcoded production secrets."""
    if app_settings.auth_secret_key is not None:
        raw = app_settings.auth_secret_key.get_secret_value().strip()
        if raw:
            return raw.encode("utf-8")
    if app_settings.app_env == "production":
        raise TokenError("AUTH_SECRET_KEY is required in production.")
    return _EPHEMERAL_DEV_SECRET.encode("utf-8")


def revoke_token(jti: str, exp: int, *, session: Session | None = None) -> None:
    """Record a revoked token identifier in memory and persistently in DB when session is provided."""
    now = int(time.time())
    with _REVOKED_LOCK:
        expired = [key for key, expiry in _REVOKED_TOKENS.items() if expiry <= now]
        for key in expired:
            del _REVOKED_TOKENS[key]
        if exp > now:
            _REVOKED_TOKENS[jti] = exp

    if session is not None and exp > now:
        try:
            session.execute(delete(RevokedToken).where(RevokedToken.expires_at <= now))
            existing = session.get(RevokedToken, jti)
            if existing is None:
                session.add(RevokedToken(jti=jti[:64], expires_at=exp))
            session.commit()
        except SQLAlchemyError:
            session.rollback()


def is_token_revoked(jti: str, *, session: Session | None = None) -> bool:
    now = int(time.time())
    with _REVOKED_LOCK:
        exp = _REVOKED_TOKENS.get(jti)
        if exp is not None:
            if exp <= now:
                del _REVOKED_TOKENS[jti]
            else:
                return True

    if session is not None:
        try:
            row_exp = session.scalar(
                select(RevokedToken.expires_at).where(RevokedToken.jti == jti[:64])
            )
            if row_exp is not None:
                if row_exp > now:
                    with _REVOKED_LOCK:
                        _REVOKED_TOKENS[jti] = row_exp
                    return True
                session.execute(delete(RevokedToken).where(RevokedToken.jti == jti[:64]))
                session.commit()
        except SQLAlchemyError:
            session.rollback()
    return False


def create_access_token(
    *,
    user_id: uuid.UUID,
    username: str,
    role: UserRole,
    app_settings: Settings,
) -> tuple[str, int]:
    """Mint an HS256 JWT access token and return (token, expires_in_seconds)."""
    now = int(time.time())
    ttl_seconds = app_settings.auth_token_ttl_minutes * 60
    exp = now + ttl_seconds
    header = {"alg": "HS256", "typ": "JWT"}
    payload = {
        "sub": str(user_id),
        "username": username,
        "role": role.value,
        "jti": uuid.uuid4().hex,
        "iat": now,
        "exp": exp,
    }
    h_b64 = _b64url_encode(json.dumps(header, separators=(",", ":"), sort_keys=True).encode("utf-8"))
    p_b64 = _b64url_encode(json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8"))
    signing_input = f"{h_b64}.{p_b64}".encode("ascii")
    sig = hmac.new(resolve_signing_secret(app_settings), signing_input, hashlib.sha256).digest()
    return f"{h_b64}.{p_b64}.{_b64url_encode(sig)}", ttl_seconds


def decode_access_token(
    token: str,
    *,
    app_settings: Settings,
    session: Session | None = None,
) -> TokenPayload:
    """Decode and strictly verify signature, algorithm, expiration, role, and revocation."""
    if not token or len(token) > 2048:
        raise TokenError("Invalid token")
    parts = token.split(".")
    if len(parts) != 3:
        raise TokenError("Malformed JWT structure")

    h_b64, p_b64, s_b64 = parts
    try:
        header = json.loads(_b64url_decode(h_b64).decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise TokenError("Malformed token header") from exc

    if not isinstance(header, dict) or header.get("alg") != "HS256":
        raise TokenError("Unsupported token algorithm")

    signing_input = f"{h_b64}.{p_b64}".encode("ascii")
    expected_sig = hmac.new(resolve_signing_secret(app_settings), signing_input, hashlib.sha256).digest()
    provided_sig = _b64url_decode(s_b64)
    if not hmac.compare_digest(expected_sig, provided_sig):
        raise TokenError("Invalid token signature")

    try:
        claims = json.loads(_b64url_decode(p_b64).decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise TokenError("Malformed token payload") from exc

    if not isinstance(claims, dict):
        raise TokenError("Invalid token payload")

    now = int(time.time())
    exp = claims.get("exp")
    iat = claims.get("iat")
    sub = claims.get("sub")
    username = claims.get("username")
    role_raw = claims.get("role")
    jti = claims.get("jti")

    if (
        not isinstance(exp, int)
        or not isinstance(iat, int)
        or not isinstance(sub, str)
        or not isinstance(username, str)
        or not isinstance(jti, str)
        or not isinstance(role_raw, str)
    ):
        raise TokenError("Missing required token claims")

    if exp <= now:
        raise TokenError("Token has expired")

    try:
        uuid.UUID(sub)
        role = UserRole(role_raw)
    except ValueError as exc:
        raise TokenError("Invalid subject or role claim") from exc

    if is_token_revoked(jti, session=session):
        raise TokenError("Token has been revoked")

    return TokenPayload(
        sub=sub,
        username=username,
        role=role,
        jti=jti,
        iat=iat,
        exp=exp,
    )
