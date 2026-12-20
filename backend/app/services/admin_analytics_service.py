"""Real database-backed analytics for the SchemeProof AI Admin Dashboard (zero fabricated metrics)."""

from __future__ import annotations

import json
from collections import Counter
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import Request
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.core import database
from app.models import (
    AdminAuditLog,
    EligibilityEvent,
    FraudReport,
    ReviewStatus,
    Scheme,
    SecurityAuditLog,
    User,
    UserRole,
    VerificationEvent,
)
from app.verification import load_saved_evaluation_metrics

_R3_REPORT_PATH = Path(__file__).resolve().parents[2] / "docs" / "r3_evaluation_report.json"


def _parse_iso_date(raw: str | None) -> date | None:
    if not raw or not raw.strip():
        return None
    try:
        return date.fromisoformat(raw.strip()[:10])
    except ValueError:
        return None


def _date_bounds_utc(date_from: str | None, date_to: str | None) -> tuple[datetime | None, datetime | None]:
    start_d = _parse_iso_date(date_from)
    end_d = _parse_iso_date(date_to)
    start_dt = (
        datetime(start_d.year, start_d.month, start_d.day, 0, 0, 0, tzinfo=timezone.utc)
        if start_d is not None
        else None
    )
    end_dt = (
        datetime(end_d.year, end_d.month, end_d.day, 23, 59, 59, 999999, tzinfo=timezone.utc)
        if end_d is not None
        else None
    )
    return start_dt, end_dt


def _bucket_by_day(timestamps: list[datetime | None], *, max_days: int = 14) -> list[dict[str, Any]]:
    counts: Counter[str] = Counter()
    for ts in timestamps:
        if ts is None:
            continue
        day = ts.strftime("%Y-%m-%d")
        counts[day] += 1
    if not counts:
        return []
    ordered_days = sorted(counts.keys())[-max_days:]
    return [{"date": day, "count": counts[day]} for day in ordered_days]


def _load_saved_r3_summary() -> dict[str, Any] | None:
    if not _R3_REPORT_PATH.is_file():
        return None
    try:
        raw = json.loads(_R3_REPORT_PATH.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            return None
        return {
            "evaluated_at": raw.get("evaluated_at"),
            "total_profiles": raw.get("total_profiles"),
            "passed_profiles": raw.get("passed_profiles"),
            "failed_profiles": raw.get("failed_profiles"),
            "rule_engine_accuracy": raw.get("rule_engine_accuracy"),
            "meets_target": raw.get("meets_target"),
        }
    except (OSError, json.JSONDecodeError):
        return None


def get_dashboard_stats(session: Session, request: Request) -> dict[str, Any]:
    """Return real DB-derived KPIs, trend series, recent activities, and system health."""
    total_users = int(session.scalar(select(func.count()).select_from(User)) or 0)
    citizen_users = int(
        session.scalar(select(func.count()).select_from(User).where(User.role == UserRole.CITIZEN)) or 0
    )
    admin_users = int(
        session.scalar(select(func.count()).select_from(User).where(User.role == UserRole.ADMIN)) or 0
    )
    active_users = int(
        session.scalar(select(func.count()).select_from(User).where(User.is_active.is_(True))) or 0
    )

    total_schemes = int(session.scalar(select(func.count()).select_from(Scheme)) or 0)
    active_schemes = int(
        session.scalar(select(func.count()).select_from(Scheme).where(Scheme.is_active.is_(True))) or 0
    )

    ver_rows = list(session.scalars(select(VerificationEvent).order_by(VerificationEvent.created_at.desc())).all())
    elig_rows = list(session.scalars(select(EligibilityEvent).order_by(EligibilityEvent.created_at.desc())).all())
    user_dates = list(session.scalars(select(User.created_at)).all())

    verdict_counts: Counter[str] = Counter(r.verdict for r in ver_rows)
    suspicious_verifications = int(
        verdict_counts.get("LIKELY_FAKE", 0) + verdict_counts.get("MISLEADING", 0)
    )

    pending_fraud_reports = int(
        session.scalar(
            select(func.count())
            .select_from(FraudReport)
            .where(FraudReport.moderation_status == "PENDING_REVIEW")
        )
        or 0
    )
    failed_logins_count = int(
        session.scalar(
            select(func.count())
            .select_from(SecurityAuditLog)
            .where(SecurityAuditLog.action == "AUTH_LOGIN_FAILURE")
        )
        or 0
    )
    total_admin_activities = int(session.scalar(select(func.count()).select_from(AdminAuditLog)) or 0)

    recent_admin_rows = list(
        session.scalars(
            select(AdminAuditLog)
            .options(selectinload(AdminAuditLog.admin_user))
            .order_by(AdminAuditLog.created_at.desc(), AdminAuditLog.id.desc())
            .limit(8)
        ).all()
    )
    latest_schemes = list(
        session.scalars(
            select(Scheme)
            .order_by(Scheme.updated_at.desc(), Scheme.slug.asc())
            .limit(6)
        ).all()
    )

    app_settings = getattr(request.app.state, "settings", None)
    prewarm = getattr(request.app.state, "ocr_prewarm", None)
    poller = getattr(request.app.state, "telegram_poller", None)
    db_up = database.database_is_up()

    return {
        "generated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "cards": {
            "total_users": total_users,
            "citizen_users": citizen_users,
            "admin_users": admin_users,
            "active_users": active_users,
            "total_schemes": total_schemes,
            "active_schemes": active_schemes,
            "total_verifications": len(ver_rows),
            "suspicious_verifications": suspicious_verifications,
            "total_eligibility_checks": len(elig_rows),
            "total_admin_activities": total_admin_activities,
            "pending_fraud_reports": pending_fraud_reports,
            "failed_logins_count": failed_logins_count,
        },
        "charts": {
            "verification_daily_trend": _bucket_by_day([r.created_at for r in ver_rows]),
            "verification_verdict_distribution": [
                {"label": label, "count": int(verdict_counts.get(label, 0))}
                for label in ("LIKELY_GENUINE", "MISLEADING", "LIKELY_FAKE", "UNKNOWN_NEEDS_REVIEW")
            ],
            "eligibility_daily_trend": _bucket_by_day([r.created_at for r in elig_rows]),
            "user_registration_daily_trend": _bucket_by_day(user_dates),
        },
        "recent_activities": [
            {
                "id": str(row.id),
                "action": row.action,
                "actor": row.admin_user.username if row.admin_user else str(row.admin_user_id),
                "target": f"{row.target_type}:{row.target_id}" if row.target_type else "-",
                "summary": row.summary,
                "created_at": row.created_at.isoformat() if row.created_at else None,
            }
            for row in recent_admin_rows
        ],
        "latest_scheme_updates": [
            {
                "slug": s.slug,
                "name": s.name,
                "verification_status": s.verification_status.value,
                "is_active": s.is_active,
                "last_verified_at": s.last_verified_at.isoformat() if s.last_verified_at else None,
                "updated_at": s.updated_at.isoformat() if s.updated_at else None,
            }
            for s in latest_schemes
        ],
        "system_status": {
            "api_status": "UP",
            "database_up": db_up,
            "ocr_ready": bool(prewarm.ready) if prewarm is not None else False,
            "ocr_engine": prewarm.engine_name if prewarm is not None else "uninitialized",
            "telegram_mode": getattr(app_settings, "telegram_mode", "disabled"),
            "telegram_polling_active": bool(poller is not None and poller.is_running),
            "ai_provider": getattr(app_settings, "ai_provider", "fallback"),
            "app_env": getattr(app_settings, "app_env", "development"),
        },
    }


def list_verification_monitoring(
    session: Session,
    *,
    search: str | None = None,
    verdict: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    limit: int = 25,
    offset: int = 0,
) -> dict[str, Any]:
    """Query anonymized R1/R2 verification events with distributions and filters."""
    all_rows = list(session.scalars(select(VerificationEvent).order_by(VerificationEvent.created_at.desc())).all())
    verdict_counts: Counter[str] = Counter()
    risk_category_counts: Counter[str] = Counter()
    for row in all_rows:
        verdict_counts[row.verdict] += 1
        for cat in row.risk_categories_json or []:
            if isinstance(cat, str) and cat.strip():
                risk_category_counts[cat.strip()] += 1

    stmt = select(VerificationEvent)
    count_stmt = select(func.count()).select_from(VerificationEvent)
    if verdict and verdict.strip():
        v = verdict.strip().upper()
        stmt = stmt.where(VerificationEvent.verdict == v)
        count_stmt = count_stmt.where(VerificationEvent.verdict == v)
    if search and search.strip():
        pattern = f"%{search.strip()}%"
        cond = or_(
            VerificationEvent.redacted_excerpt.ilike(pattern),
            VerificationEvent.explanation_summary.ilike(pattern),
            VerificationEvent.matched_scheme_slug.ilike(pattern),
        )
        stmt = stmt.where(cond)
        count_stmt = count_stmt.where(cond)

    start_dt, end_dt = _date_bounds_utc(date_from, date_to)
    if start_dt is not None:
        stmt = stmt.where(VerificationEvent.created_at >= start_dt)
        count_stmt = count_stmt.where(VerificationEvent.created_at >= start_dt)
    if end_dt is not None:
        stmt = stmt.where(VerificationEvent.created_at <= end_dt)
        count_stmt = count_stmt.where(VerificationEvent.created_at <= end_dt)

    total_filtered = int(session.scalar(count_stmt) or 0)
    page_rows = list(
        session.scalars(
            stmt.order_by(VerificationEvent.created_at.desc(), VerificationEvent.id.desc())
            .limit(limit)
            .offset(offset)
        ).all()
    )

    saved_r2 = load_saved_evaluation_metrics()
    live_meta = saved_r2.get("production_runtime_metadata") if isinstance(saved_r2, dict) else None

    return {
        "summary": {
            "total_requests": len(all_rows),
            "likely_fake_count": int(verdict_counts.get("LIKELY_FAKE", 0)),
            "misleading_count": int(verdict_counts.get("MISLEADING", 0)),
            "likely_genuine_count": int(verdict_counts.get("LIKELY_GENUINE", 0)),
            "unknown_needs_review_count": int(verdict_counts.get("UNKNOWN_NEEDS_REVIEW", 0)),
        },
        "distribution": [
            {"label": label, "count": int(verdict_counts.get(label, 0))}
            for label in ("LIKELY_GENUINE", "MISLEADING", "LIKELY_FAKE", "UNKNOWN_NEEDS_REVIEW")
        ],
        "daily_trend": _bucket_by_day([r.created_at for r in all_rows]),
        "top_risk_categories": [
            {"category": cat, "count": cnt} for cat, cnt in risk_category_counts.most_common(10)
        ],
        "classifier_info": {
            "active_model": "SchemeLinearClassifier (v2 train n=336 — read-only)",
            "v3_linear_deployed": False,
            "unknown_abstention_enforced": True,
            "ml_can_grant_genuine": False,
            "runtime_metadata": live_meta,
        },
        "items": [
            {
                "id": str(row.id),
                "created_at": row.created_at.isoformat() if row.created_at else None,
                "channel": row.channel,
                "language": row.language,
                "verdict": row.verdict,
                "risk_score": row.risk_score,
                "confidence_level": row.confidence_level,
                "matched_scheme_slug": row.matched_scheme_slug,
                "redacted_excerpt": row.redacted_excerpt,
                "explanation_summary": row.explanation_summary,
                "risk_categories": list(row.risk_categories_json or []),
            }
            for row in page_rows
        ],
        "total": total_filtered,
        "limit": limit,
        "offset": offset,
    }


def get_eligibility_monitoring(
    session: Session,
    *,
    search: str | None = None,
    limit: int = 25,
    offset: int = 0,
) -> dict[str, Any]:
    """Return R3 aggregate eligibility statistics and scheme verification review list."""
    events = list(session.scalars(select(EligibilityEvent).order_by(EligibilityEvent.created_at.desc())).all())
    outcome_counts: Counter[str] = Counter()
    scheme_check_counts: Counter[str] = Counter()
    missing_info_cases = 0

    for ev in events:
        outcome_counts[ev.outcome] += 1
        scheme_check_counts[ev.scheme_slug] += 1
        if ev.outcome == "INSUFFICIENT_INFORMATION" or ev.missing_fields_count > 0:
            missing_info_cases += 1

    schemes = list(
        session.scalars(
            select(Scheme)
            .options(
                selectinload(Scheme.sources),
                selectinload(Scheme.eligibility_rules),
                selectinload(Scheme.required_documents),
            )
            .order_by(Scheme.slug.asc())
        ).all()
    )
    status_counts: Counter[str] = Counter(s.verification_status.value for s in schemes)

    filtered_schemes = schemes
    if search and search.strip():
        needle = search.strip().lower()
        filtered_schemes = [
            s
            for s in schemes
            if needle in s.slug.lower() or needle in str(s.name.get("en", "")).lower()
        ]
    page_schemes = filtered_schemes[offset : offset + limit]

    return {
        "summary": {
            "total_checks": len(events),
            "eligible_count": int(outcome_counts.get("ELIGIBLE", 0)),
            "potentially_eligible_count": int(outcome_counts.get("POTENTIALLY_ELIGIBLE", 0)),
            "not_eligible_count": int(outcome_counts.get("NOT_ELIGIBLE", 0)),
            "missing_info_cases": missing_info_cases,
            "manual_review_count": int(outcome_counts.get("MANUAL_REVIEW", 0)),
            "scheme_verification_counts": dict(sorted(status_counts.items())),
        },
        "outcome_distribution": [
            {"label": label, "count": int(outcome_counts.get(label, 0))}
            for label in (
                "ELIGIBLE",
                "POTENTIALLY_ELIGIBLE",
                "NOT_ELIGIBLE",
                "INSUFFICIENT_INFORMATION",
                "MANUAL_REVIEW",
            )
        ],
        "most_checked_schemes": [
            {"scheme_slug": slug, "count": cnt} for slug, cnt in scheme_check_counts.most_common(10)
        ],
        "daily_trend": _bucket_by_day([ev.created_at for ev in events]),
        "recent_checks": [
            {
                "id": str(ev.id),
                "created_at": ev.created_at.isoformat() if ev.created_at else None,
                "scheme_slug": ev.scheme_slug,
                "outcome": ev.outcome,
                "is_definitive": ev.is_definitive,
                "missing_fields_count": ev.missing_fields_count,
                "conflicts_count": ev.conflicts_count,
                "language": ev.language,
            }
            for ev in events[:20]
        ],
        "schemes": [
            {
                "slug": s.slug,
                "name": s.name,
                "government_level": s.government_level.value,
                "state_code": s.state_code,
                "verification_status": s.verification_status.value,
                "is_active": s.is_active,
                "last_verified_at": s.last_verified_at.isoformat() if s.last_verified_at else None,
                "official_url": s.official_url,
                "sources_count": len(s.sources),
                "verified_rules_count": sum(1 for r in s.eligibility_rules if r.review_status == ReviewStatus.VERIFIED),
                "unverified_rules_count": sum(1 for r in s.eligibility_rules if r.review_status != ReviewStatus.VERIFIED),
                "checks_count": int(scheme_check_counts.get(s.slug, 0)),
            }
            for s in page_schemes
        ],
        "schemes_total": len(filtered_schemes),
        "limit": limit,
        "offset": offset,
    }


def get_security_center_snapshot(session: Session, request: Request) -> dict[str, Any]:
    """Return factual runtime security telemetry without fake scores or secret exposure."""
    app_settings = getattr(request.app.state, "settings", None)
    engine = database.get_engine()
    dialect_name = engine.dialect.name if engine is not None else "unconfigured"
    db_up = database.database_is_up()

    def _count_sec(action: str, *, success: bool | None = None) -> int:
        stmt = select(func.count()).select_from(SecurityAuditLog).where(SecurityAuditLog.action == action)
        if success is not None:
            stmt = stmt.where(SecurityAuditLog.success.is_(success))
        return int(session.scalar(stmt) or 0)

    recent_sec = list(
        session.scalars(
            select(SecurityAuditLog)
            .order_by(SecurityAuditLog.timestamp.desc(), SecurityAuditLog.id.desc())
            .limit(15)
        ).all()
    )
    user_ids = {r.actor_id for r in recent_sec if r.actor_id is not None}
    username_map: dict[Any, str] = {}
    if user_ids:
        for uid, uname in session.execute(select(User.id, User.username).where(User.id.in_(user_ids))).all():
            username_map[uid] = uname

    saved_r2 = load_saved_evaluation_metrics()
    r2_artifact = None
    if isinstance(saved_r2, dict) and isinstance(saved_r2.get("models"), dict):
        hyb = saved_r2["models"].get("r2_hybrid")
        if isinstance(hyb, dict):
            r2_artifact = {
                "dataset_version": saved_r2.get("dataset_version"),
                "evaluated_at": saved_r2.get("evaluated_at"),
                "accuracy": hyb.get("accuracy"),
                "macro_f1": hyb.get("macro_f1"),
            }

    return {
        "generated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "authentication": {
            "password_kdf": "salted scrypt (n=16384, r=8, p=1, stdlib)",
            "session_transport": "HttpOnly SameSite cookie proxy -> HS256 JWT",
            "persistent_token_revocation": True,
            "token_ttl_minutes": getattr(app_settings, "auth_token_ttl_minutes", 60),
            "auth_secret_configured": bool(
                app_settings is not None and app_settings.auth_secret_key is not None
            ),
        },
        "rbac": {
            "backend_enforced": True,
            "roles": ["CITIZEN", "ADMIN"],
            "citizen_idor_protection": True,
            "audit_logs_read_only": True,
        },
        "infrastructure": {
            "api_status": "UP",
            "database_up": db_up,
            "database_dialect": dialect_name,
            "postgresql_live_tested": False,
            "security_headers": [
                "X-Content-Type-Options: nosniff",
                "X-Frame-Options: DENY",
                "Referrer-Policy: no-referrer",
                "Permissions-Policy: camera=(), microphone=(), geolocation=()",
                "X-Permitted-Cross-Domain-Policies: none",
            ],
        },
        "rate_limits": {
            "store": "InMemoryRateLimiter (per-process)",
            "window_seconds": getattr(app_settings, "auth_rate_limit_window_seconds", 60),
            "auth_login_limit": getattr(app_settings, "auth_login_rate_limit", 5),
            "protected_api_limit": getattr(app_settings, "api_protected_rate_limit", 60),
            "verify_and_eligibility_limit": getattr(app_settings, "verify_rate_limit", 120),
            "max_request_body_bytes": getattr(app_settings, "max_request_body_bytes", 65536),
        },
        "environment": {
            "app_env": getattr(app_settings, "app_env", "development"),
            "database_url_set": bool(app_settings is not None and app_settings.database_url is not None),
            "cors_origins_count": len(getattr(app_settings, "cors_origins", [])),
            "wildcard_cors": "*" in getattr(app_settings, "cors_origins", []),
            "ai_provider": getattr(app_settings, "ai_provider", "fallback"),
            "telegram_mode": getattr(app_settings, "telegram_mode", "disabled"),
            "telegram_token_set": bool(
                app_settings is not None and app_settings.telegram_bot_token is not None
            ),
        },
        "event_counts": {
            "failed_logins": _count_sec("AUTH_LOGIN_FAILURE"),
            "successful_logins": _count_sec("AUTH_LOGIN_SUCCESS"),
            "rbac_forbidden": _count_sec("AUTHZ_FORBIDDEN"),
            "idor_denied": _count_sec("AUTHZ_IDOR_DENIED"),
            "rate_limit_exceeded": _count_sec("RATE_LIMIT_EXCEEDED"),
        },
        "evaluation_artifacts": {
            "r2_hybrid_verifier": r2_artifact,
            "r3_rule_engine": _load_saved_r3_summary(),
        },
        "recent_security_events": [
            {
                "id": str(row.id),
                "timestamp": row.timestamp.isoformat() if row.timestamp else None,
                "actor_id": str(row.actor_id) if row.actor_id else None,
                "actor_username": username_map.get(row.actor_id) if row.actor_id else None,
                "actor_role": row.actor_role,
                "action": row.action,
                "target_resource": row.target_resource,
                "success": row.success,
                "metadata_json": dict(row.metadata_json or {}),
            }
            for row in recent_sec
        ],
    }
