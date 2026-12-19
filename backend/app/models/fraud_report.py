"""Anonymized citizen fraud-report model for emerging scam alerts and admin moderation."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, ForeignKey, Index, Integer, JSON, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.mixins import TimestampMixin


class FraudReport(TimestampMixin, Base):
    """Stores strictly PII-redacted suspicious-message reports (never raw OTP/Aadhaar/phone/IP)."""

    __tablename__ = "fraud_reports"
    __table_args__ = (
        Index("ix_fraud_reports_moderation_status", "moderation_status"),
        Index("ix_fraud_reports_created_at", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    redacted_excerpt: Mapped[str] = mapped_column(Text, nullable=False)
    channel: Mapped[str] = mapped_column(String(30), nullable=False, default="WHATSAPP")
    language: Mapped[str] = mapped_column(String(10), nullable=False, default="en")
    auto_verdict: Mapped[str] = mapped_column(String(40), nullable=False)
    risk_score: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    extracted_domains: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    detected_patterns: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    matched_scheme_slug: Mapped[str | None] = mapped_column(String(100), nullable=True)
    moderation_status: Mapped[str] = mapped_column(String(30), nullable=False, default="PENDING_REVIEW")
    moderator_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    def safe_domains(self) -> list[str]:
        val: Any = self.extracted_domains
        return [str(x) for x in val] if isinstance(val, list) else []

    def safe_patterns(self) -> list[str]:
        val: Any = self.detected_patterns
        return [str(x) for x in val] if isinstance(val, list) else []
