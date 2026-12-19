"""Privacy-safe citizen fraud report submission, trend aggregation, and admin moderation."""

from __future__ import annotations

import uuid
from collections import Counter
from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import AdminAuditLog, FraudReport, User
from app.verification.enums import MessageChannel
from app.verification.normalizer import redact_sensitive_text, sanitize_forwarded_message
from app.verification.verifier import verify_forwarded_message

ModerationStatus = Literal["PENDING_REVIEW", "CONFIRMED_SCAM", "NEEDS_INFO", "DISMISSED"]

_HONESTY_NOTE = (
    "Pending citizen reports are unverified signals and are NEVER counted as confirmed scams "
    "until reviewed by an administrator against official government records."
)


class FraudReportCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message: str = Field(min_length=10, max_length=4000)
    channel: MessageChannel = MessageChannel.WHATSAPP
    language: Literal["en", "te", "hi"] = "en"


class FraudReportModerateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    moderation_status: ModerationStatus
    moderator_note: str | None = Field(default=None, max_length=500)


class FraudReportNotFoundError(LookupError):
    """Raised when a requested fraud report ID does not exist."""


def _serialize_report(report: FraudReport) -> dict[str, Any]:
    return {
        "id": str(report.id),
        "redacted_excerpt": report.redacted_excerpt,
        "channel": report.channel,
        "language": report.language,
        "auto_verdict": report.auto_verdict,
        "risk_score": report.risk_score,
        "extracted_domains": report.safe_domains(),
        "detected_patterns": report.safe_patterns(),
        "matched_scheme_slug": report.matched_scheme_slug,
        "moderation_status": report.moderation_status,
        "moderator_note": report.moderator_note,
        "reviewed_at": report.reviewed_at.isoformat() if report.reviewed_at else None,
        "created_at": report.created_at.isoformat() if report.created_at else None,
    }


def submit_fraud_report(session: Session, payload: FraudReportCreateRequest) -> dict[str, Any]:
    """Analyze message via R1/R2 verifier and store ONLY a PII-redacted anonymized report."""
    cleaned = sanitize_forwarded_message(payload.message)
    result = verify_forwarded_message(
        session,
        cleaned,
        channel=payload.channel,
        language=payload.language,
    )

    # Strictly redact PII before truncating to a short excerpt — never store raw input/IP/phone/OTP.
    redacted_excerpt = redact_sensitive_text(result.analyzed_text or cleaned)[:500].strip()
    domains = sorted(
        {
            u.host.strip().lower()
            for u in result.urls
            if u.host and u.is_suspicious
        }
    )
    patterns = sorted({p.code for p in result.suspicious_phrases if p.code})
    matched_slug = result.matched_schemes[0].slug if result.matched_schemes else None

    report = FraudReport(
        redacted_excerpt=redacted_excerpt,
        channel=payload.channel.value,
        language=payload.language,
        auto_verdict=result.verdict.value,
        risk_score=int(result.risk_score),
        extracted_domains=domains,
        detected_patterns=patterns,
        matched_scheme_slug=matched_slug,
        moderation_status="PENDING_REVIEW",
    )
    session.add(report)
    session.commit()
    session.refresh(report)

    return {
        "report": _serialize_report(report),
        "privacy_notice": (
            "Your report is stored anonymously after redacting OTPs, phone numbers, Aadhaar, "
            "and account digits. It enters admin moderation as PENDING_REVIEW."
        ),
        "verification_summary": {
            "verdict": result.verdict.value,
            "risk_score": int(result.risk_score),
            "confidence_level": result.confidence_level.value,
            "summary": result.summary,
        },
    }


def get_fraud_alert_trends(session: Session) -> dict[str, Any]:
    """Aggregate real DB fraud report trends strictly separating confirmed vs pending reports."""
    reports = list(
        session.scalars(select(FraudReport).order_by(FraudReport.created_at.desc())).all()
    )
    status_counts: Counter[str] = Counter()
    domain_counts: Counter[str] = Counter()
    pattern_counts: Counter[str] = Counter()
    scheme_counts: Counter[str] = Counter()
    confirmed_alerts: list[dict[str, Any]] = []

    for rec in reports:
        status_counts[rec.moderation_status] += 1
        if rec.moderation_status != "DISMISSED":
            for dom in rec.safe_domains():
                domain_counts[dom] += 1
            for pat in rec.safe_patterns():
                pattern_counts[pat] += 1
            if rec.matched_scheme_slug:
                scheme_counts[rec.matched_scheme_slug] += 1
        if rec.moderation_status == "CONFIRMED_SCAM" and len(confirmed_alerts) < 10:
            confirmed_alerts.append(_serialize_report(rec))

    return {
        "total_reports": len(reports),
        "confirmed_scam_count": status_counts.get("CONFIRMED_SCAM", 0),
        "pending_review_count": status_counts.get("PENDING_REVIEW", 0),
        "needs_info_count": status_counts.get("NEEDS_INFO", 0),
        "dismissed_count": status_counts.get("DISMISSED", 0),
        "top_suspicious_domains": [
            {"domain": dom, "count": cnt} for dom, cnt in domain_counts.most_common(10)
        ],
        "top_scam_patterns": [
            {"pattern": pat, "count": cnt} for pat, cnt in pattern_counts.most_common(10)
        ],
        "top_targeted_schemes": [
            {"scheme_slug": slug, "count": cnt} for slug, cnt in scheme_counts.most_common(10)
        ],
        "confirmed_alerts": confirmed_alerts,
        "honesty_note": _HONESTY_NOTE,
    }


def list_fraud_reports_for_admin(
    session: Session,
    *,
    status_filter: str | None = None,
    limit: int = 25,
    offset: int = 0,
) -> dict[str, Any]:
    stmt = select(FraudReport)
    count_stmt = select(func.count(FraudReport.id))
    if status_filter:
        stmt = stmt.where(FraudReport.moderation_status == status_filter)
        count_stmt = count_stmt.where(FraudReport.moderation_status == status_filter)
    total = int(session.scalar(count_stmt) or 0)
    rows = list(
        session.scalars(
            stmt.order_by(FraudReport.created_at.desc()).limit(limit).offset(offset)
        ).all()
    )
    return {
        "items": [_serialize_report(r) for r in rows],
        "total": total,
        "limit": limit,
        "offset": offset,
    }


def moderate_fraud_report(
    session: Session,
    admin_user: User,
    report_id: uuid.UUID,
    payload: FraudReportModerateRequest,
) -> dict[str, Any]:
    report = session.get(FraudReport, report_id)
    if report is None:
        raise FraudReportNotFoundError(f"Fraud report '{report_id}' not found.")

    old_status = report.moderation_status
    safe_note = redact_sensitive_text(payload.moderator_note.strip()) if payload.moderator_note and payload.moderator_note.strip() else None

    report.moderation_status = payload.moderation_status
    report.moderator_note = safe_note
    report.reviewed_by_user_id = admin_user.id
    report.reviewed_at = datetime.now(timezone.utc)

    summary = f"Moderated fraud report {report.id}: {old_status} -> {payload.moderation_status}"
    if safe_note:
        summary += f" | note: {safe_note[:160]}"

    session.add(
        AdminAuditLog(
            admin_user_id=admin_user.id,
            action="ADMIN_MODERATE_FRAUD_REPORT",
            target_type="fraud_report",
            target_id=str(report.id),
            summary=summary,
        )
    )
    session.commit()
    session.refresh(report)
    return _serialize_report(report)
