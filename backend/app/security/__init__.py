"""Security helpers for hashing, JWT tokens, RBAC dependencies, rate limiting, and middleware."""

from app.security.audit import (
    SensitiveDataLogFilter,
    record_security_audit,
    sanitize_audit_metadata,
    scrub_log_text,
)
from app.security.dependencies import (
    enforce_auth_rate_limit,
    enforce_protected_rate_limit,
    enforce_rate_limit,
    get_app_settings,
    get_current_token_and_user,
    get_current_user,
    get_rate_limiter,
    require_admin,
    require_role,
)
from app.security.middleware import RequestSizeLimitMiddleware, SecurityHeadersMiddleware
from app.security.passwords import (
    DUMMY_PASSWORD_HASH,
    hash_password,
    validate_password_strength,
    verify_password,
)
from app.security.rate_limit import InMemoryRateLimiter, extract_client_ip
from app.security.tokens import (
    TokenError,
    TokenPayload,
    create_access_token,
    decode_access_token,
    is_token_revoked,
    revoke_token,
)

__all__ = [
    "DUMMY_PASSWORD_HASH",
    "InMemoryRateLimiter",
    "RequestSizeLimitMiddleware",
    "SecurityHeadersMiddleware",
    "SensitiveDataLogFilter",
    "TokenError",
    "TokenPayload",
    "create_access_token",
    "decode_access_token",
    "enforce_auth_rate_limit",
    "enforce_protected_rate_limit",
    "enforce_rate_limit",
    "extract_client_ip",
    "get_app_settings",
    "get_current_token_and_user",
    "get_current_user",
    "get_rate_limiter",
    "hash_password",
    "is_token_revoked",
    "record_security_audit",
    "require_admin",
    "require_role",
    "revoke_token",
    "sanitize_audit_metadata",
    "scrub_log_text",
    "validate_password_strength",
    "verify_password",
]
