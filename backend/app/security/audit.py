"""Sanitized structured security audit logging and sensitive-data log redaction filter."""

from __future__ import annotations

import logging
import re
import uuid
from typing import Any

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.models.security_audit_log import SecurityAuditLog
from app.verification.normalizer import redact_sensitive_text

_SENSITIVE_KEY_TOKENS = (
    "password",
    "passwd",
    "secret",
    "token",
    "authorization",
    "cookie",
    "otp",
    "aadhaar",
    "pan",
    "bank",
    "account",
    "credential",
    "api_key",
)

_BEARER_RE = re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._\-+/=]{8,}")
_KV_SECRET_RE = re.compile(
    r"(?i)\b(password|passwd|secret|api_key|token|otp|authorization)\s*[:=]\s*([^\s,;\"']+)"
)


def scrub_log_text(text: str) -> str:
    """Redact Bearer tokens, key=value secrets, and PII digits from log/audit strings."""
    cleaned = _BEARER_RE.sub("Bearer [redacted]", text)
    cleaned = _KV_SECRET_RE.sub(r"\1=[redacted]", cleaned)
    cleaned = redact_sensitive_text(cleaned)
    return " ".join(cleaned.split())


def sanitize_audit_metadata(metadata: dict[str, Any] | None, *, _depth: int = 0) -> dict[str, Any]:
    """Recursively remove secret/PII keys and redact sensitive strings before persistence."""
    if not metadata or _depth > 3:
        return {}
    safe: dict[str, Any] = {}
    for raw_key, value in list(metadata.items())[:25]:
        key = str(raw_key)[:64]
        lowered = key.lower()
        if any(tok in lowered for tok in _SENSITIVE_KEY_TOKENS):
            safe[key] = "[redacted]"
            continue
        if isinstance(value, (bool, int, float)) or value is None:
            safe[key] = value
        elif isinstance(value, str):
            safe[key] = scrub_log_text(value)[:240]
        elif isinstance(value, dict):
            safe[key] = sanitize_audit_metadata(value, _depth=_depth + 1)
        elif isinstance(value, (list, tuple)):
            safe[key] = [
                scrub_log_text(str(item))[:100]
                if not isinstance(item, (bool, int, float))
                else item
                for item in list(value)[:15]
            ]
        else:
            safe[key] = scrub_log_text(str(value))[:120]
    return safe


def record_security_audit(
    session: Session,
    *,
    action: str,
    target_resource: str,
    success: bool,
    actor_id: uuid.UUID | None = None,
    actor_role: str = "ANONYMOUS",
    metadata: dict[str, Any] | None = None,
    commit: bool = False,
) -> SecurityAuditLog | None:
    """Persist a structured security audit event safely without ever storing secrets/PII."""
    entry = SecurityAuditLog(
        actor_id=actor_id,
        actor_role=(actor_role or "ANONYMOUS")[:24],
        action=action[:100],
        target_resource=scrub_log_text(target_resource)[:200],
        success=bool(success),
        metadata_json=sanitize_audit_metadata(metadata),
    )
    try:
        session.add(entry)
        if commit:
            session.commit()
        else:
            session.flush()
        return entry
    except SQLAlchemyError:
        if commit:
            session.rollback()
        return None


class SensitiveDataLogFilter(logging.Filter):
    """Logging filter that strips Bearer tokens, passwords, OTPs, and PII digits."""

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            rendered = record.getMessage()
            redacted = scrub_log_text(rendered)
            if redacted != rendered:
                record.msg = redacted
                record.args = ()
        except Exception:
            pass
        return True
