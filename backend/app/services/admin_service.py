"""Administrator governance service and sanitized audit logging."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.models import AdminAuditLog, Scheme, User, UserRole
from app.schemas.api import (
    AdminAuditLogItemResponse,
    AdminAuditLogListResponse,
    AdminOverviewResponse,
    AdminSchemeVerificationUpdateRequest,
    AdminUserListResponse,
    SchemeSummaryResponse,
    UserProfileResponse,
)
from app.services.auth_service import to_user_profile
from app.services.scheme_service import get_scheme_detail
from app.verification.normalizer import redact_sensitive_text


class AdminResourceNotFoundError(LookupError):
    """Raised when a target user or scheme cannot be found."""


class AdminSelfModificationError(ValueError):
    """Raised when an administrator attempts an unsafe self-modification."""


def _sanitize_audit_summary(summary: str) -> str:
    redacted = redact_sensitive_text(summary)
    collapsed = " ".join(redacted.split())
    return collapsed[:300]


def record_admin_audit(
    session: Session,
    admin_user: User,
    action: str,
    *,
    target_type: str | None = None,
    target_id: str | None = None,
    summary: str,
) -> AdminAuditLog:
    """Persist an admin audit event without storing secrets or sensitive PII."""
    entry = AdminAuditLog(
        admin_user_id=admin_user.id,
        action=action[:100],
        target_type=target_type[:64] if target_type else None,
        target_id=target_id[:150] if target_id else None,
        summary=_sanitize_audit_summary(summary),
    )
    session.add(entry)
    session.flush()
    return entry


def get_admin_overview(session: Session, admin_user: User) -> AdminOverviewResponse:
    total_users = int(session.scalar(select(func.count()).select_from(User)) or 0)
    active_users = int(
        session.scalar(select(func.count()).select_from(User).where(User.is_active.is_(True))) or 0
    )
    admin_users = int(
        session.scalar(
            select(func.count()).select_from(User).where(User.role == UserRole.ADMIN)
        )
        or 0
    )
    citizen_users = int(
        session.scalar(
            select(func.count()).select_from(User).where(User.role == UserRole.CITIZEN)
        )
        or 0
    )
    total_schemes = int(session.scalar(select(func.count()).select_from(Scheme)) or 0)

    status_rows = session.execute(
        select(Scheme.verification_status, func.count(Scheme.id)).group_by(Scheme.verification_status)
    ).all()
    by_status = {
        (status.value if hasattr(status, "value") else str(status)): int(cnt)
        for status, cnt in status_rows
    }

    record_admin_audit(
        session,
        admin_user,
        "ADMIN_VIEW_OVERVIEW",
        target_type="SYSTEM",
        target_id="overview",
        summary=f"Administrator '{admin_user.username}' viewed governance overview.",
    )
    session.commit()

    total_audit_logs = int(session.scalar(select(func.count()).select_from(AdminAuditLog)) or 0)
    return AdminOverviewResponse(
        total_users=total_users,
        active_users=active_users,
        admin_users=admin_users,
        citizen_users=citizen_users,
        total_schemes=total_schemes,
        schemes_by_verification_status=dict(sorted(by_status.items())),
        total_audit_logs=total_audit_logs,
    )


def list_users_for_admin(
    session: Session,
    admin_user: User,
    *,
    limit: int = 20,
    offset: int = 0,
) -> AdminUserListResponse:
    total = int(session.scalar(select(func.count()).select_from(User)) or 0)
    users = list(
        session.scalars(
            select(User).order_by(User.created_at.desc(), User.username.asc()).limit(limit).offset(offset)
        ).all()
    )
    record_admin_audit(
        session,
        admin_user,
        "ADMIN_LIST_USERS",
        target_type="USER",
        target_id=f"limit={limit},offset={offset}",
        summary=f"Administrator '{admin_user.username}' listed user accounts ({len(users)} returned).",
    )
    session.commit()

    return AdminUserListResponse(
        items=[to_user_profile(u) for u in users],
        total=total,
        limit=limit,
        offset=offset,
    )


def update_user_status(
    session: Session,
    admin_user: User,
    target_user_id: uuid.UUID,
    *,
    is_active: bool,
) -> UserProfileResponse:
    if target_user_id == admin_user.id and not is_active:
        raise AdminSelfModificationError("Administrators cannot deactivate their own active account.")

    target = session.scalar(select(User).where(User.id == target_user_id))
    if target is None:
        raise AdminResourceNotFoundError("User account not found.")

    previous_status = target.is_active
    target.is_active = is_active
    record_admin_audit(
        session,
        admin_user,
        "ADMIN_UPDATE_USER_STATUS",
        target_type="USER",
        target_id=str(target.id),
        summary=(
            f"Updated user '{target.username}' active status from {previous_status} to {is_active}."
        ),
    )
    session.commit()
    session.refresh(target)
    return to_user_profile(target)


def update_scheme_verification(
    session: Session,
    admin_user: User,
    slug: str,
    payload: AdminSchemeVerificationUpdateRequest,
) -> SchemeSummaryResponse:
    scheme = session.scalar(
        select(Scheme)
        .where(Scheme.slug == slug)
        .options(
            selectinload(Scheme.category),
            selectinload(Scheme.sources),
            selectinload(Scheme.eligibility_rules),
        )
    )
    if scheme is None:
        raise AdminResourceNotFoundError(f"Scheme '{slug}' not found.")

    old_status = scheme.verification_status.value
    scheme.verification_status = payload.verification_status
    scheme.last_verified_at = datetime.now(timezone.utc)
    if payload.is_active is not None:
        scheme.is_active = payload.is_active

    note_suffix = f" Note: {payload.review_note}" if payload.review_note else ""
    record_admin_audit(
        session,
        admin_user,
        "ADMIN_UPDATE_SCHEME_STATUS",
        target_type="SCHEME",
        target_id=scheme.slug,
        summary=(
            f"Changed '{scheme.slug}' verification_status {old_status} -> "
            f"{payload.verification_status.value}.{note_suffix}"
        ),
    )
    session.commit()

    detail = get_scheme_detail(session, scheme.slug)
    assert detail is not None
    verified_rules = sum(1 for r in detail.eligibility_rules if r.review_status.value == "VERIFIED")
    unverified_rules = len(detail.eligibility_rules) - verified_rules
    return SchemeSummaryResponse(
        slug=detail.slug,
        name=detail.name,
        short_description=detail.short_description,
        category=detail.category,
        government_level=detail.government_level,
        state_code=detail.state_code,
        official_url=detail.official_url,
        verification_status=detail.verification_status,
        last_verified_at=detail.last_verified_at,
        is_active=detail.is_active,
        sources_count=len(detail.sources),
        verified_rules_count=verified_rules,
        unverified_rules_count=unverified_rules,
    )


def list_audit_logs(
    session: Session,
    admin_user: User,
    *,
    limit: int = 50,
    offset: int = 0,
) -> AdminAuditLogListResponse:
    total = int(session.scalar(select(func.count()).select_from(AdminAuditLog)) or 0)
    rows = list(
        session.scalars(
            select(AdminAuditLog)
            .options(selectinload(AdminAuditLog.admin_user))
            .order_by(AdminAuditLog.created_at.desc(), AdminAuditLog.id.desc())
            .limit(limit)
            .offset(offset)
        ).all()
    )
    return AdminAuditLogListResponse(
        items=[
            AdminAuditLogItemResponse(
                id=row.id,
                admin_user_id=row.admin_user_id,
                admin_username=row.admin_user.username if row.admin_user else None,
                action=row.action,
                target_type=row.target_type,
                target_id=row.target_id,
                summary=row.summary,
                created_at=row.created_at,
            )
            for row in rows
        ],
        total=total,
        limit=limit,
        offset=offset,
    )
