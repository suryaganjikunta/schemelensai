"""SQLAlchemy models for anonymized verification and eligibility telemetry events."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Integer, String, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.mixins import JSONValue


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class VerificationEvent(Base):
    """Privacy-safe telemetry record for R1/R2 message & screenshot verification monitoring.

    Stores ONLY redacted excerpts, verdict metadata, and risk categories — never raw messages,
    OTPs, Aadhaar/PAN/phone numbers, passwords, or tokens.
    """

    __tablename__ = "verification_events"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=_utc_now,
        server_default=func.now(),
        index=True,
        nullable=False,
    )
    channel: Mapped[str] = mapped_column(String(30), nullable=False)
    language: Mapped[str] = mapped_column(String(10), nullable=False, default="en")
    verdict: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    risk_score: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    confidence_level: Mapped[str] = mapped_column(String(20), nullable=False, default="LOW")
    matched_scheme_slug: Mapped[str | None] = mapped_column(String(150), index=True, nullable=True)
    redacted_excerpt: Mapped[str] = mapped_column(String(280), nullable=False)
    explanation_summary: Mapped[str] = mapped_column(String(400), nullable=False)
    risk_categories_json: Mapped[list[str]] = mapped_column(JSONValue, default=list, nullable=False)


class EligibilityEvent(Base):
    """Anonymized telemetry record for R3 eligibility monitoring (zero citizen profile inputs)."""

    __tablename__ = "eligibility_events"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=_utc_now,
        server_default=func.now(),
        index=True,
        nullable=False,
    )
    scheme_slug: Mapped[str] = mapped_column(String(150), index=True, nullable=False)
    outcome: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    is_definitive: Mapped[bool] = mapped_column(Boolean, nullable=False)
    missing_fields_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    conflicts_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    language: Mapped[str] = mapped_column(String(10), nullable=False, default="en")
