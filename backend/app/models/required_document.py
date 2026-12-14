import uuid
from typing import TYPE_CHECKING, Any

from sqlalchemy import Boolean, Enum, ForeignKey, String, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.enums import ReviewStatus
from app.models.mixins import LocalizedText, TimestampMixin

if TYPE_CHECKING:
    from app.models.scheme import Scheme
    from app.models.source import SchemeSource


class RequiredDocument(TimestampMixin, Base):
    __tablename__ = "required_documents"
    __table_args__ = (
        UniqueConstraint("scheme_id", "document_key", name="uq_required_documents_scheme_key"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    scheme_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("schemes.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    source_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("scheme_sources.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    document_key: Mapped[str] = mapped_column(String(100), nullable=False)
    name: Mapped[dict[str, Any]] = mapped_column(LocalizedText, nullable=False)
    description: Mapped[dict[str, Any] | None] = mapped_column(LocalizedText, nullable=True)
    is_mandatory: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    review_status: Mapped[ReviewStatus] = mapped_column(
        Enum(ReviewStatus, name="review_status", native_enum=True, create_constraint=True),
        default=ReviewStatus.NEEDS_REVIEW,
        index=True,
        nullable=False,
    )

    scheme: Mapped["Scheme"] = relationship(back_populates="required_documents")
    source: Mapped["SchemeSource"] = relationship(back_populates="required_documents")
