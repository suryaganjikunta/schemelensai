import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import Boolean, CheckConstraint, DateTime, Enum, ForeignKey, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.enums import GovernmentLevel, VerificationStatus
from app.models.mixins import LocalizedText, TimestampMixin

if TYPE_CHECKING:
    from app.models.category import SchemeCategory
    from app.models.eligibility_rule import EligibilityRule
    from app.models.required_document import RequiredDocument
    from app.models.source import SchemeSource


class Scheme(TimestampMixin, Base):
    __tablename__ = "schemes"
    __table_args__ = (
        CheckConstraint(
            "(government_level = 'CENTRAL' AND state_code IS NULL) "
            "OR (government_level = 'STATE' AND state_code IS NOT NULL)",
            name="government_level_state_code",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    slug: Mapped[str] = mapped_column(String(150), unique=True, index=True, nullable=False)
    category_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("scheme_categories.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    government_level: Mapped[GovernmentLevel] = mapped_column(
        Enum(GovernmentLevel, name="government_level", native_enum=True, create_constraint=True),
        index=True,
        nullable=False,
    )
    state_code: Mapped[str | None] = mapped_column(String(10), index=True, nullable=True)
    department: Mapped[dict[str, Any]] = mapped_column(LocalizedText, nullable=False)
    name: Mapped[dict[str, Any]] = mapped_column(LocalizedText, nullable=False)
    short_description: Mapped[dict[str, Any]] = mapped_column(LocalizedText, nullable=False)
    benefit_summary: Mapped[dict[str, Any] | None] = mapped_column(LocalizedText, nullable=True)
    application_process: Mapped[dict[str, Any] | None] = mapped_column(LocalizedText, nullable=True)
    application_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    official_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    verification_status: Mapped[VerificationStatus] = mapped_column(
        Enum(VerificationStatus, name="verification_status", native_enum=True, create_constraint=True),
        default=VerificationStatus.UNVERIFIED,
        index=True,
        nullable=False,
    )
    last_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True, nullable=False)

    category: Mapped["SchemeCategory"] = relationship(back_populates="schemes")
    sources: Mapped[list["SchemeSource"]] = relationship(
        back_populates="scheme",
        cascade="all, delete-orphan",
        order_by="SchemeSource.source_key",
    )
    eligibility_rules: Mapped[list["EligibilityRule"]] = relationship(
        back_populates="scheme",
        cascade="all, delete-orphan",
        order_by="EligibilityRule.rule_key",
    )
    required_documents: Mapped[list["RequiredDocument"]] = relationship(
        back_populates="scheme",
        cascade="all, delete-orphan",
        order_by="RequiredDocument.document_key",
    )
