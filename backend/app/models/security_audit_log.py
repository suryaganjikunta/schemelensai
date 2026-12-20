"""SQLAlchemy model for structured security, authentication, and authorization audit events."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import Boolean, DateTime, ForeignKey, String, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.mixins import JSONValue


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class SecurityAuditLog(Base):
    """Immutable-by-convention audit log covering logins, failures, RBAC/IDOR denials, and CRUD."""

    __tablename__ = "security_audit_logs"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=_utc_now,
        server_default=func.now(),
        index=True,
        nullable=False,
    )
    actor_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    actor_role: Mapped[str] = mapped_column(String(24), default="ANONYMOUS", nullable=False)
    action: Mapped[str] = mapped_column(String(100), index=True, nullable=False)
    target_resource: Mapped[str] = mapped_column(String(200), nullable=False)
    success: Mapped[bool] = mapped_column(Boolean, index=True, nullable=False)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSONValue, default=dict, nullable=False)
