import uuid
from datetime import date
from typing import TYPE_CHECKING

from sqlalchemy import Date, ForeignKey, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.mixins import TimestampMixin

if TYPE_CHECKING:
    from app.models.eligibility_rule import EligibilityRule
    from app.models.required_document import RequiredDocument
    from app.models.scheme import Scheme


class SchemeSource(TimestampMixin, Base):
    __tablename__ = "scheme_sources"
    __table_args__ = (
        UniqueConstraint("scheme_id", "source_key", name="uq_scheme_sources_scheme_key"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    scheme_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("schemes.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    source_key: Mapped[str] = mapped_column(String(100), nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    url: Mapped[str] = mapped_column(String(1000), nullable=False)
    authority: Mapped[str] = mapped_column(String(250), nullable=False)
    document_type: Mapped[str] = mapped_column(String(50), nullable=False)
    published_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    accessed_at: Mapped[date] = mapped_column(Date, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    scheme: Mapped["Scheme"] = relationship(back_populates="sources")
    eligibility_rules: Mapped[list["EligibilityRule"]] = relationship(back_populates="source")
    required_documents: Mapped[list["RequiredDocument"]] = relationship(back_populates="source")
