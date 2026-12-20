"""Owner-scoped citizen bookmarks, sanitized eligibility history, and data-deletion service."""

from __future__ import annotations

import uuid

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import CitizenBookmark, CitizenEligibilityRecord, Scheme, User
from app.schemas.api import (
    CitizenBookmarkCreateRequest,
    CitizenBookmarkItemResponse,
    CitizenBookmarkListResponse,
    CitizenDataDeletionResponse,
    CitizenEligibilityRecordCreateRequest,
    CitizenEligibilityRecordListResponse,
    CitizenEligibilityRecordResponse,
)
from app.security.audit import record_security_audit, scrub_log_text


class CitizenResourceNotFoundError(LookupError):
    """Raised when a bookmark, history record, or scheme does not exist."""


class CitizenOwnershipError(PermissionError):
    """Raised when a user tries to read or delete another user's private record (IDOR)."""


def _to_record_response(row: CitizenEligibilityRecord) -> CitizenEligibilityRecordResponse:
    return CitizenEligibilityRecordResponse(
        id=row.id,
        scheme_slug=row.scheme_slug,
        outcome=row.outcome,
        is_definitive=row.is_definitive,
        summary=row.summary,
        verified_rules_count=row.verified_rules_count,
        unverified_rules_count=row.unverified_rules_count,
        missing_fields=list(row.missing_fields_json or []),
        created_at=row.created_at,
    )


def list_bookmarks(session: Session, user: User) -> CitizenBookmarkListResponse:
    rows = list(
        session.scalars(
            select(CitizenBookmark)
            .where(CitizenBookmark.user_id == user.id)
            .order_by(CitizenBookmark.created_at.desc(), CitizenBookmark.scheme_slug.asc())
        ).all()
    )
    return CitizenBookmarkListResponse(
        items=[
            CitizenBookmarkItemResponse(
                id=row.id,
                scheme_slug=row.scheme_slug,
                created_at=row.created_at,
            )
            for row in rows
        ],
        total=len(rows),
    )


def add_bookmark(
    session: Session,
    user: User,
    payload: CitizenBookmarkCreateRequest,
) -> CitizenBookmarkItemResponse:
    scheme = session.scalar(select(Scheme.slug).where(Scheme.slug == payload.scheme_slug))
    if scheme is None:
        raise CitizenResourceNotFoundError(f"Scheme '{payload.scheme_slug}' not found.")

    existing = session.scalar(
        select(CitizenBookmark).where(
            CitizenBookmark.user_id == user.id,
            CitizenBookmark.scheme_slug == payload.scheme_slug,
        )
    )
    if existing is None:
        existing = CitizenBookmark(user_id=user.id, scheme_slug=payload.scheme_slug)
        session.add(existing)
        record_security_audit(
            session,
            action="CITIZEN_BOOKMARK_ADDED",
            target_resource=f"scheme:{payload.scheme_slug}",
            success=True,
            actor_id=user.id,
            actor_role=user.role.value,
        )
        session.commit()
        session.refresh(existing)

    return CitizenBookmarkItemResponse(
        id=existing.id,
        scheme_slug=existing.scheme_slug,
        created_at=existing.created_at,
    )


def remove_bookmark(session: Session, user: User, scheme_slug: str) -> None:
    bookmark = session.scalar(
        select(CitizenBookmark).where(
            CitizenBookmark.user_id == user.id,
            CitizenBookmark.scheme_slug == scheme_slug,
        )
    )
    if bookmark is None:
        raise CitizenResourceNotFoundError("Bookmark not found.")
    session.delete(bookmark)
    record_security_audit(
        session,
        action="CITIZEN_BOOKMARK_REMOVED",
        target_resource=f"scheme:{scheme_slug}",
        success=True,
        actor_id=user.id,
        actor_role=user.role.value,
    )
    session.commit()


def list_eligibility_records(session: Session, user: User) -> CitizenEligibilityRecordListResponse:
    rows = list(
        session.scalars(
            select(CitizenEligibilityRecord)
            .where(CitizenEligibilityRecord.user_id == user.id)
            .order_by(CitizenEligibilityRecord.created_at.desc(), CitizenEligibilityRecord.id.desc())
            .limit(100)
        ).all()
    )
    return CitizenEligibilityRecordListResponse(
        items=[_to_record_response(row) for row in rows],
        total=len(rows),
    )


def save_eligibility_record(
    session: Session,
    user: User,
    payload: CitizenEligibilityRecordCreateRequest,
) -> CitizenEligibilityRecordResponse:
    scheme = session.scalar(select(Scheme.slug).where(Scheme.slug == payload.scheme_slug))
    if scheme is None:
        raise CitizenResourceNotFoundError(f"Scheme '{payload.scheme_slug}' not found.")

    sanitized_fields = [
        scrub_log_text(name)[:80] for name in payload.missing_fields[:50] if name.strip()
    ]
    record = CitizenEligibilityRecord(
        user_id=user.id,
        scheme_slug=payload.scheme_slug,
        outcome=payload.outcome.value,
        is_definitive=payload.is_definitive,
        summary=scrub_log_text(payload.summary)[:500],
        verified_rules_count=payload.verified_rules_count,
        unverified_rules_count=payload.unverified_rules_count,
        missing_fields_json=sanitized_fields,
    )
    session.add(record)
    session.flush()
    record_security_audit(
        session,
        action="CITIZEN_RECORD_SAVED",
        target_resource=f"eligibility_record:{record.id}",
        success=True,
        actor_id=user.id,
        actor_role=user.role.value,
        metadata={"scheme_slug": payload.scheme_slug, "outcome": payload.outcome.value},
    )
    session.commit()
    session.refresh(record)
    return _to_record_response(record)


def get_eligibility_record_owned(
    session: Session,
    user: User,
    record_id: uuid.UUID,
) -> CitizenEligibilityRecordResponse:
    record = session.scalar(
        select(CitizenEligibilityRecord).where(CitizenEligibilityRecord.id == record_id)
    )
    if record is None:
        raise CitizenResourceNotFoundError("Eligibility record not found.")
    if record.user_id != user.id:
        record_security_audit(
            session,
            action="AUTHZ_IDOR_DENIED",
            target_resource=f"eligibility_record:{record_id}",
            success=False,
            actor_id=user.id,
            actor_role=user.role.value,
            metadata={"operation": "READ", "reason": "not_owner"},
            commit=True,
        )
        raise CitizenOwnershipError("You do not have permission to access this record.")
    return _to_record_response(record)


def delete_eligibility_record_owned(
    session: Session,
    user: User,
    record_id: uuid.UUID,
) -> None:
    record = session.scalar(
        select(CitizenEligibilityRecord).where(CitizenEligibilityRecord.id == record_id)
    )
    if record is None:
        raise CitizenResourceNotFoundError("Eligibility record not found.")
    if record.user_id != user.id:
        record_security_audit(
            session,
            action="AUTHZ_IDOR_DENIED",
            target_resource=f"eligibility_record:{record_id}",
            success=False,
            actor_id=user.id,
            actor_role=user.role.value,
            metadata={"operation": "DELETE", "reason": "not_owner"},
            commit=True,
        )
        raise CitizenOwnershipError("You do not have permission to delete this record.")
    session.delete(record)
    record_security_audit(
        session,
        action="CITIZEN_RECORD_DELETED",
        target_resource=f"eligibility_record:{record_id}",
        success=True,
        actor_id=user.id,
        actor_role=user.role.value,
    )
    session.commit()


def delete_all_citizen_data(session: Session, user: User) -> CitizenDataDeletionResponse:
    bm_res = session.execute(delete(CitizenBookmark).where(CitizenBookmark.user_id == user.id))
    rec_res = session.execute(
        delete(CitizenEligibilityRecord).where(CitizenEligibilityRecord.user_id == user.id)
    )
    deleted_bookmarks = int(bm_res.rowcount or 0)
    deleted_records = int(rec_res.rowcount or 0)
    record_security_audit(
        session,
        action="CITIZEN_DELETE_DATA",
        target_resource=f"user:{user.id}",
        success=True,
        actor_id=user.id,
        actor_role=user.role.value,
        metadata={
            "deleted_bookmarks": deleted_bookmarks,
            "deleted_eligibility_records": deleted_records,
        },
    )
    session.commit()
    return CitizenDataDeletionResponse(
        deleted_bookmarks=deleted_bookmarks,
        deleted_eligibility_records=deleted_records,
        message="All saved bookmarks and eligibility history records for your account were deleted.",
    )
