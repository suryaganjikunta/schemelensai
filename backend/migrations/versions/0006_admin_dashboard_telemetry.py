"""Add anonymized verification_events and eligibility_events tables for admin monitoring.

Revision ID: 0006_admin_dashboard_telemetry
Revises: 0005_r3_r4_upgrades
Create Date: 2026-12-19 20:50:00+05:30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0006_admin_dashboard_telemetry"
down_revision: str | Sequence[str] | None = "0005_r3_r4_upgrades"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    is_pg = bind.dialect.name == "postgresql"
    json_type: sa.types.TypeEngine[object] = postgresql.JSONB() if is_pg else sa.JSON()

    op.create_table(
        "verification_events",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("channel", sa.String(length=30), nullable=False),
        sa.Column("language", sa.String(length=10), nullable=False),
        sa.Column("verdict", sa.String(length=40), nullable=False),
        sa.Column("risk_score", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("confidence_level", sa.String(length=20), nullable=False),
        sa.Column("matched_scheme_slug", sa.String(length=150), nullable=True),
        sa.Column("redacted_excerpt", sa.String(length=280), nullable=False),
        sa.Column("explanation_summary", sa.String(length=400), nullable=False),
        sa.Column("risk_categories_json", json_type, nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_verification_events"),
    )
    op.create_index("ix_verification_events_created_at", "verification_events", ["created_at"], unique=False)
    op.create_index("ix_verification_events_verdict", "verification_events", ["verdict"], unique=False)
    op.create_index(
        "ix_verification_events_matched_scheme_slug",
        "verification_events",
        ["matched_scheme_slug"],
        unique=False,
    )

    op.create_table(
        "eligibility_events",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("scheme_slug", sa.String(length=150), nullable=False),
        sa.Column("outcome", sa.String(length=40), nullable=False),
        sa.Column("is_definitive", sa.Boolean(), nullable=False),
        sa.Column("missing_fields_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("conflicts_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("language", sa.String(length=10), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_eligibility_events"),
    )
    op.create_index("ix_eligibility_events_created_at", "eligibility_events", ["created_at"], unique=False)
    op.create_index("ix_eligibility_events_scheme_slug", "eligibility_events", ["scheme_slug"], unique=False)
    op.create_index("ix_eligibility_events_outcome", "eligibility_events", ["outcome"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_eligibility_events_outcome", table_name="eligibility_events")
    op.drop_index("ix_eligibility_events_scheme_slug", table_name="eligibility_events")
    op.drop_index("ix_eligibility_events_created_at", table_name="eligibility_events")
    op.drop_table("eligibility_events")

    op.drop_index("ix_verification_events_matched_scheme_slug", table_name="verification_events")
    op.drop_index("ix_verification_events_verdict", table_name="verification_events")
    op.drop_index("ix_verification_events_created_at", table_name="verification_events")
    op.drop_table("verification_events")
