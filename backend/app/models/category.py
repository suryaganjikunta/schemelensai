import uuid
from typing import TYPE_CHECKING, Any

from sqlalchemy import String, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.mixins import LocalizedText, TimestampMixin

if TYPE_CHECKING:
    from app.models.scheme import Scheme


class SchemeCategory(TimestampMixin, Base):
    __tablename__ = "scheme_categories"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    slug: Mapped[str] = mapped_column(String(100), unique=True, index=True, nullable=False)
    name: Mapped[dict[str, Any]] = mapped_column(LocalizedText, nullable=False)
    description: Mapped[dict[str, Any] | None] = mapped_column(LocalizedText, nullable=True)

    schemes: Mapped[list["Scheme"]] = relationship(back_populates="category")
