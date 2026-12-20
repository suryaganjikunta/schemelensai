"""SQLAlchemy models for user-owned citizen bookmarks and sanitized eligibility history."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, UniqueConstraint, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.mixins import JSONValue


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class CitizenBookmark(Base):
    """Citizen-owned bookmark referencing a government scheme slug."""

    __tablename__ = "citizen_bookmarks"
    __table_args__ = (
        UniqueConstraint("user_id", "scheme_slug", name="uq_citizen_bookmarks_user_scheme"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    scheme_slug: Mapped[str] = mapped_column(
        String(150),
        ForeignKey("schemes.slug", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=_utc_now,
        server_default=func.now(),
        index=True,
        nullable=False,
    )


class CitizenEligibilityRecord(Base):
    """Citizen-owned sanitized eligibility check summary (zero raw applicant values stored)."""

    __tablename__ = "citizen_eligibility_records"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    scheme_slug: Mapped[str] = mapped_column(
        String(150),
        ForeignKey("schemes.slug", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    outcome: Mapped[str] = mapped_column(String(40), nullable=False)
    is_definitive: Mapped[bool] = mapped_column(Boolean, nullable=False)
    summary: Mapped[str] = mapped_column(String(500), nullable=False)
    verified_rules_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    unverified_rules_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    missing_fields_json: Mapped[list[str]] = mapped_column(JSONValue, default=list, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=_utc_now,
        server_default=func.now(),
        index=True,
        nullable=False,
    )
