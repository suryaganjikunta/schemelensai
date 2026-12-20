"""Administrator governance service and sanitized audit logging."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.models import (
    AdminAuditLog,
    CitizenBookmark,
    CitizenEligibilityRecord,
    GovernmentLevel,
    ReviewStatus,
    Scheme,
    SchemeCategory,
    SchemeSource,
    SecurityAuditLog,
    User,
    UserRole,
    VerificationStatus,
)
from app.schemas.api import (
    AdminAuditLogItemResponse,
    AdminAuditLogListResponse,
    AdminOverviewResponse,
    AdminSchemeCreateRequest,
    AdminSchemeUpdateRequest,
    AdminSchemeVerificationUpdateRequest,
    AdminUserListResponse,
    SchemeDetailResponse,
    SchemeSummaryResponse,
    SecurityAuditLogItemResponse,
    SecurityAuditLogListResponse,
    UserProfileResponse,
)
from app.security.audit import record_security_audit
from app.services.auth_service import to_user_profile
from app.services.scheme_service import get_scheme_detail
from app.verification.normalizer import redact_sensitive_text


class AdminResourceNotFoundError(LookupError):
    """Raised when a target user, category, or scheme cannot be found."""


class AdminConflictError(ValueError):
    """Raised when creating a scheme whose slug already exists or violates constraints."""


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
    search: str | None = None,
    role: UserRole | None = None,
    is_active: bool | None = None,
    limit: int = 20,
    offset: int = 0,
) -> AdminUserListResponse:
    from sqlalchemy import or_

    stmt = select(User)
    count_stmt = select(func.count()).select_from(User)
    if search and search.strip():
        pat = f"%{search.strip()}%"
        cond = or_(User.username.ilike(pat), User.email.ilike(pat), User.full_name.ilike(pat))
        stmt = stmt.where(cond)
        count_stmt = count_stmt.where(cond)
    if role is not None:
        stmt = stmt.where(User.role == role)
        count_stmt = count_stmt.where(User.role == role)
    if is_active is not None:
        stmt = stmt.where(User.is_active.is_(is_active))
        count_stmt = count_stmt.where(User.is_active.is_(is_active))

    total = int(session.scalar(count_stmt) or 0)
    users = list(
        session.scalars(
            stmt.order_by(User.created_at.desc(), User.username.asc()).limit(limit).offset(offset)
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


def update_user_role(
    session: Session,
    admin_user: User,
    target_user_id: uuid.UUID,
    *,
    role: UserRole,
) -> UserProfileResponse:
    if target_user_id == admin_user.id and role != UserRole.ADMIN:
        raise AdminSelfModificationError("Administrators cannot revoke their own ADMIN role.")

    target = session.scalar(select(User).where(User.id == target_user_id))
    if target is None:
        raise AdminResourceNotFoundError("User account not found.")

    if target.role == UserRole.ADMIN and role != UserRole.ADMIN:
        active_admins = int(
            session.scalar(
                select(func.count())
                .select_from(User)
                .where(User.role == UserRole.ADMIN, User.is_active.is_(True))
            )
            or 0
        )
        if active_admins <= 1 and target.is_active:
            raise AdminSelfModificationError("Cannot demote the last active administrator account.")

    previous_role = target.role.value
    target.role = role
    record_admin_audit(
        session,
        admin_user,
        "ADMIN_UPDATE_USER_ROLE",
        target_type="USER",
        target_id=str(target.id),
        summary=f"Updated user '{target.username}' role from {previous_role} to {role.value}.",
    )
    record_security_audit(
        session,
        action="ADMIN_UPDATE_USER_ROLE",
        target_resource=f"user:{target.id}",
        success=True,
        actor_id=admin_user.id,
        actor_role=admin_user.role.value,
        metadata={"previous_role": previous_role, "new_role": role.value},
    )
    session.commit()
    session.refresh(target)
    return to_user_profile(target)


def get_user_activity_for_admin(
    session: Session,
    target_user_id: uuid.UUID,
) -> dict[str, object]:
    target = session.scalar(select(User).where(User.id == target_user_id))
    if target is None:
        raise AdminResourceNotFoundError("User account not found.")

    bookmarks_count = int(
        session.scalar(
            select(func.count()).select_from(CitizenBookmark).where(CitizenBookmark.user_id == target.id)
        )
        or 0
    )
    records_count = int(
        session.scalar(
            select(func.count())
            .select_from(CitizenEligibilityRecord)
            .where(CitizenEligibilityRecord.user_id == target.id)
        )
        or 0
    )
    events = list(
        session.scalars(
            select(SecurityAuditLog)
            .where(SecurityAuditLog.actor_id == target.id)
            .order_by(SecurityAuditLog.timestamp.desc(), SecurityAuditLog.id.desc())
            .limit(15)
        ).all()
    )
    return {
        "user": to_user_profile(target).model_dump(mode="json"),
        "bookmarks_count": bookmarks_count,
        "saved_eligibility_records_count": records_count,
        "recent_events": [
            {
                "id": str(ev.id),
                "timestamp": ev.timestamp.isoformat() if ev.timestamp else None,
                "action": ev.action,
                "target_resource": ev.target_resource,
                "success": ev.success,
                "metadata_json": dict(ev.metadata_json or {}),
            }
            for ev in events
        ],
    }


def list_schemes_for_admin(
    session: Session,
    *,
    search: str | None = None,
    category: str | None = None,
    government_level: GovernmentLevel | None = None,
    state_code: str | None = None,
    verification_status: VerificationStatus | None = None,
    is_active: bool | None = None,
    limit: int = 25,
    offset: int = 0,
) -> dict[str, object]:
    stmt = (
        select(Scheme)
        .options(
            selectinload(Scheme.category),
            selectinload(Scheme.sources),
            selectinload(Scheme.eligibility_rules),
            selectinload(Scheme.required_documents),
        )
        .order_by(Scheme.slug.asc())
    )
    if category and category.strip():
        stmt = stmt.join(Scheme.category).where(SchemeCategory.slug == category.strip().lower())
    if government_level is not None:
        stmt = stmt.where(Scheme.government_level == government_level)
    if state_code and state_code.strip():
        stmt = stmt.where(func.upper(Scheme.state_code) == state_code.strip().upper())
    if verification_status is not None:
        stmt = stmt.where(Scheme.verification_status == verification_status)
    if is_active is not None:
        stmt = stmt.where(Scheme.is_active.is_(is_active))

    all_schemes = list(session.scalars(stmt).all())
    if search and search.strip():
        needle = search.strip().lower()
        all_schemes = [
            s
            for s in all_schemes
            if needle in s.slug.lower()
            or needle in str(s.name.get("en", "")).lower()
            or needle in str(s.department.get("en", "")).lower()
        ]

    total = len(all_schemes)
    page = all_schemes[offset : offset + limit]
    return {
        "items": [
            {
                "slug": s.slug,
                "name": s.name,
                "short_description": s.short_description,
                "department": s.department,
                "benefit_summary": s.benefit_summary,
                "application_process": s.application_process,
                "application_url": s.application_url,
                "official_url": s.official_url,
                "category_slug": s.category.slug if s.category else "",
                "category_name": s.category.name if s.category else {"en": ""},
                "government_level": s.government_level.value,
                "state_code": s.state_code,
                "verification_status": s.verification_status.value,
                "is_active": s.is_active,
                "last_verified_at": s.last_verified_at.isoformat() if s.last_verified_at else None,
                "updated_at": s.updated_at.isoformat() if s.updated_at else None,
                "sources_count": len(s.sources),
                "documents_count": len(s.required_documents),
                "verified_rules_count": sum(1 for r in s.eligibility_rules if r.review_status == ReviewStatus.VERIFIED),
                "unverified_rules_count": sum(1 for r in s.eligibility_rules if r.review_status != ReviewStatus.VERIFIED),
            }
            for s in page
        ],
        "total": total,
        "limit": limit,
        "offset": offset,
    }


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
    record_security_audit(
        session,
        action="ADMIN_UPDATE_USER_STATUS",
        target_resource=f"user:{target.id}",
        success=True,
        actor_id=admin_user.id,
        actor_role=admin_user.role.value,
        metadata={"previous_active": previous_status, "new_active": is_active},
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
    record_security_audit(
        session,
        action="ADMIN_UPDATE_SCHEME_STATUS",
        target_resource=f"scheme:{scheme.slug}",
        success=True,
        actor_id=admin_user.id,
        actor_role=admin_user.role.value,
        metadata={
            "previous_status": old_status,
            "new_status": payload.verification_status.value,
            "is_active": scheme.is_active,
        },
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


def create_scheme_for_admin(
    session: Session,
    admin_user: User,
    payload: AdminSchemeCreateRequest,
) -> SchemeDetailResponse:
    if payload.government_level == GovernmentLevel.CENTRAL and payload.state_code is not None:
        raise AdminConflictError("Central schemes must not set state_code.")
    if payload.government_level == GovernmentLevel.STATE and not payload.state_code:
        raise AdminConflictError("State schemes must set state_code.")

    if session.scalar(select(Scheme.id).where(Scheme.slug == payload.slug)) is not None:
        raise AdminConflictError(f"Scheme '{payload.slug}' already exists.")

    category = session.scalar(
        select(SchemeCategory).where(SchemeCategory.slug == payload.category_slug.strip().lower())
    )
    if category is None:
        raise AdminResourceNotFoundError(f"Category '{payload.category_slug}' not found.")

    scheme = Scheme(
        slug=payload.slug,
        category_id=category.id,
        government_level=payload.government_level,
        state_code=payload.state_code.strip().upper() if payload.state_code else None,
        department=payload.department.model_dump(exclude_none=True),
        name=payload.name.model_dump(exclude_none=True),
        short_description=payload.short_description.model_dump(exclude_none=True),
        benefit_summary=payload.benefit_summary.model_dump(exclude_none=True)
        if payload.benefit_summary
        else None,
        application_process=payload.application_process.model_dump(exclude_none=True)
        if payload.application_process
        else None,
        official_url=payload.official_url,
        application_url=payload.application_url,
        verification_status=payload.verification_status,
        last_verified_at=datetime.now(timezone.utc),
        is_active=payload.is_active,
    )
    session.add(scheme)
    session.flush()

    for src in payload.sources:
        session.add(
            SchemeSource(
                scheme_id=scheme.id,
                source_key=src.source_key.strip(),
                title=src.title.strip(),
                url=src.url,
                authority=src.authority.strip(),
                document_type=src.document_type.strip().upper(),
                published_date=src.published_date,
                accessed_at=src.accessed_at,
                notes=src.notes,
            )
        )

    record_admin_audit(
        session,
        admin_user,
        "ADMIN_CREATE_SCHEME",
        target_type="SCHEME",
        target_id=scheme.slug,
        summary=f"Created scheme '{scheme.slug}' ({scheme.verification_status.value}).",
    )
    record_security_audit(
        session,
        action="ADMIN_CREATE_SCHEME",
        target_resource=f"scheme:{scheme.slug}",
        success=True,
        actor_id=admin_user.id,
        actor_role=admin_user.role.value,
        metadata={"government_level": scheme.government_level.value, "status": scheme.verification_status.value},
    )
    session.commit()

    detail = get_scheme_detail(session, scheme.slug)
    assert detail is not None
    return detail


def update_scheme_for_admin(
    session: Session,
    admin_user: User,
    slug: str,
    payload: AdminSchemeUpdateRequest,
) -> SchemeDetailResponse:
    scheme = session.scalar(select(Scheme).where(Scheme.slug == slug))
    if scheme is None:
        raise AdminResourceNotFoundError(f"Scheme '{slug}' not found.")

    changed_fields: list[str] = []
    if payload.category_slug is not None:
        cat = session.scalar(
            select(SchemeCategory).where(SchemeCategory.slug == payload.category_slug.strip().lower())
        )
        if cat is None:
            raise AdminResourceNotFoundError(f"Category '{payload.category_slug}' not found.")
        scheme.category_id = cat.id
        changed_fields.append("category_slug")

    target_level = payload.government_level if payload.government_level is not None else scheme.government_level
    target_state = (
        payload.state_code.strip().upper()
        if payload.state_code is not None
        else (None if payload.government_level == GovernmentLevel.CENTRAL else scheme.state_code)
    )
    if target_level == GovernmentLevel.CENTRAL and target_state is not None:
        raise AdminConflictError("Central schemes must not set state_code.")
    if target_level == GovernmentLevel.STATE and not target_state:
        raise AdminConflictError("State schemes must set state_code.")
    if payload.government_level is not None:
        scheme.government_level = target_level
        changed_fields.append("government_level")
    if payload.state_code is not None or payload.government_level == GovernmentLevel.CENTRAL:
        scheme.state_code = target_state
        changed_fields.append("state_code")

    if payload.name is not None:
        scheme.name = payload.name.model_dump(exclude_none=True)
        changed_fields.append("name")
    if payload.short_description is not None:
        scheme.short_description = payload.short_description.model_dump(exclude_none=True)
        changed_fields.append("short_description")
    if payload.benefit_summary is not None:
        scheme.benefit_summary = payload.benefit_summary.model_dump(exclude_none=True)
        changed_fields.append("benefit_summary")
    if payload.department is not None:
        scheme.department = payload.department.model_dump(exclude_none=True)
        changed_fields.append("department")
    if payload.application_process is not None:
        scheme.application_process = payload.application_process.model_dump(exclude_none=True)
        changed_fields.append("application_process")
    if payload.official_url is not None:
        scheme.official_url = payload.official_url
        changed_fields.append("official_url")
    if payload.application_url is not None:
        scheme.application_url = payload.application_url
        changed_fields.append("application_url")
    if payload.verification_status is not None:
        scheme.verification_status = payload.verification_status
        scheme.last_verified_at = datetime.now(timezone.utc)
        changed_fields.append("verification_status")
    if payload.is_active is not None:
        scheme.is_active = payload.is_active
        changed_fields.append("is_active")
    if payload.add_source is not None:
        src = payload.add_source
        existing_src = session.scalar(
            select(SchemeSource).where(
                SchemeSource.scheme_id == scheme.id,
                SchemeSource.source_key == src.source_key.strip(),
            )
        )
        if existing_src is None:
            session.add(
                SchemeSource(
                    scheme_id=scheme.id,
                    source_key=src.source_key.strip(),
                    title=src.title.strip(),
                    url=src.url,
                    authority=src.authority.strip(),
                    document_type=src.document_type.strip().upper(),
                    published_date=src.published_date,
                    accessed_at=src.accessed_at,
                    notes=src.notes,
                )
            )
            changed_fields.append("add_source")
        else:
            raise AdminConflictError(f"Source key '{src.source_key}' already exists for '{slug}'.")

    note_suffix = f" Note: {payload.review_note}" if payload.review_note else ""
    record_admin_audit(
        session,
        admin_user,
        "ADMIN_UPDATE_SCHEME",
        target_type="SCHEME",
        target_id=scheme.slug,
        summary=f"Updated scheme '{scheme.slug}' fields={','.join(changed_fields) or 'none'}.{note_suffix}",
    )
    record_security_audit(
        session,
        action="ADMIN_UPDATE_SCHEME",
        target_resource=f"scheme:{scheme.slug}",
        success=True,
        actor_id=admin_user.id,
        actor_role=admin_user.role.value,
        metadata={"changed_fields": changed_fields, "is_active": scheme.is_active},
    )
    session.commit()

    detail = get_scheme_detail(session, scheme.slug)
    assert detail is not None
    return detail


def deactivate_scheme_for_admin(
    session: Session,
    admin_user: User,
    slug: str,
    *,
    review_note: str | None = None,
) -> SchemeDetailResponse:
    scheme = session.scalar(select(Scheme).where(Scheme.slug == slug))
    if scheme is None:
        raise AdminResourceNotFoundError(f"Scheme '{slug}' not found.")

    scheme.is_active = False
    note_suffix = f" Note: {review_note}" if review_note else ""
    record_admin_audit(
        session,
        admin_user,
        "ADMIN_DEACTIVATE_SCHEME",
        target_type="SCHEME",
        target_id=scheme.slug,
        summary=f"Deactivated scheme '{scheme.slug}'.{note_suffix}",
    )
    record_security_audit(
        session,
        action="ADMIN_DEACTIVATE_SCHEME",
        target_resource=f"scheme:{scheme.slug}",
        success=True,
        actor_id=admin_user.id,
        actor_role=admin_user.role.value,
        metadata={"is_active": False},
    )
    session.commit()

    detail = get_scheme_detail(session, scheme.slug)
    assert detail is not None
    return detail


def list_security_audit_logs(
    session: Session,
    *,
    action: str | None = None,
    success: bool | None = None,
    search: str | None = None,
    actor: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> SecurityAuditLogListResponse:
    from datetime import date as _date
    from sqlalchemy import or_

    stmt = select(SecurityAuditLog)
    count_stmt = select(func.count()).select_from(SecurityAuditLog)
    if action and action.strip():
        clean_action = action.strip()
        stmt = stmt.where(SecurityAuditLog.action == clean_action)
        count_stmt = count_stmt.where(SecurityAuditLog.action == clean_action)
    if success is not None:
        stmt = stmt.where(SecurityAuditLog.success.is_(success))
        count_stmt = count_stmt.where(SecurityAuditLog.success.is_(success))
    if search and search.strip():
        pat = f"%{search.strip()}%"
        cond = or_(
            SecurityAuditLog.action.ilike(pat),
            SecurityAuditLog.target_resource.ilike(pat),
            SecurityAuditLog.actor_role.ilike(pat),
        )
        stmt = stmt.where(cond)
        count_stmt = count_stmt.where(cond)
    if actor and actor.strip():
        actor_clean = actor.strip()
        matched_ids = list(
            session.scalars(
                select(User.id).where(
                    or_(User.username.ilike(f"%{actor_clean}%"), User.email.ilike(f"%{actor_clean}%"))
                )
            ).all()
        )
        actor_conds = [SecurityAuditLog.actor_role.ilike(f"%{actor_clean}%")]
        if matched_ids:
            actor_conds.append(SecurityAuditLog.actor_id.in_(matched_ids))
        stmt = stmt.where(or_(*actor_conds))
        count_stmt = count_stmt.where(or_(*actor_conds))
    if date_from and date_from.strip():
        try:
            d = _date.fromisoformat(date_from.strip()[:10])
            dt_from = datetime(d.year, d.month, d.day, 0, 0, 0, tzinfo=timezone.utc)
            stmt = stmt.where(SecurityAuditLog.timestamp >= dt_from)
            count_stmt = count_stmt.where(SecurityAuditLog.timestamp >= dt_from)
        except ValueError:
            pass
    if date_to and date_to.strip():
        try:
            d = _date.fromisoformat(date_to.strip()[:10])
            dt_to = datetime(d.year, d.month, d.day, 23, 59, 59, 999999, tzinfo=timezone.utc)
            stmt = stmt.where(SecurityAuditLog.timestamp <= dt_to)
            count_stmt = count_stmt.where(SecurityAuditLog.timestamp <= dt_to)
        except ValueError:
            pass

    total = int(session.scalar(count_stmt) or 0)
    rows = list(
        session.scalars(
            stmt.order_by(SecurityAuditLog.timestamp.desc(), SecurityAuditLog.id.desc())
            .limit(limit)
            .offset(offset)
        ).all()
    )
    actor_ids = {row.actor_id for row in rows if row.actor_id is not None}
    username_map: dict[uuid.UUID, str] = {}
    if actor_ids:
        for uid, uname in session.execute(select(User.id, User.username).where(User.id.in_(actor_ids))).all():
            username_map[uid] = uname

    return SecurityAuditLogListResponse(
        items=[
            SecurityAuditLogItemResponse(
                id=row.id,
                timestamp=row.timestamp,
                actor_id=row.actor_id,
                actor_username=username_map.get(row.actor_id) if row.actor_id else None,
                actor_role=row.actor_role,
                action=row.action,
                target_resource=row.target_resource,
                success=row.success,
                metadata_json=dict(row.metadata_json or {}),
            )
            for row in rows
        ],
        total=total,
        limit=limit,
        offset=offset,
    )
