import uuid
from typing import TYPE_CHECKING, Any

from sqlalchemy import Boolean, Enum, ForeignKey, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.enums import ReviewStatus, RuleOperator
from app.models.mixins import JSONValue, LocalizedText, TimestampMixin

if TYPE_CHECKING:
    from app.models.scheme import Scheme
    from app.models.source import SchemeSource


class EligibilityRule(TimestampMixin, Base):
    __tablename__ = "eligibility_rules"
    __table_args__ = (
        UniqueConstraint("scheme_id", "rule_key", name="uq_eligibility_rules_scheme_key"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    scheme_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("schemes.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    # NOT NULL: every eligibility rule must cite a supporting official source.
    source_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("scheme_sources.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    rule_key: Mapped[str] = mapped_column(String(100), nullable=False)
    field_name: Mapped[str] = mapped_column(String(100), nullable=False)
    operator: Mapped[RuleOperator] = mapped_column(
        Enum(RuleOperator, name="rule_operator", native_enum=True, create_constraint=True),
        nullable=False,
    )
    rule_value: Mapped[dict[str, Any]] = mapped_column(JSONValue, nullable=False)
    description: Mapped[dict[str, Any]] = mapped_column(LocalizedText, nullable=False)
    is_mandatory: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_exclusion: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    review_status: Mapped[ReviewStatus] = mapped_column(
        Enum(ReviewStatus, name="review_status", native_enum=True, create_constraint=True),
        default=ReviewStatus.NEEDS_REVIEW,
        index=True,
        nullable=False,
    )
    source_excerpt: Mapped[str | None] = mapped_column(Text, nullable=True)

    scheme: Mapped["Scheme"] = relationship(back_populates="eligibility_rules")
    source: Mapped["SchemeSource"] = relationship(back_populates="eligibility_rules")
