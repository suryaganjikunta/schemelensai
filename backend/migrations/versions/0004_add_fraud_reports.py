"""Add fraud_reports table for anonymized scam reports and admin moderation.

Revision ID: 0004_add_fraud_reports
Revises: 0003_add_revoked_tokens
Create Date: 2026-12-19 12:35:00+05:30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004_add_fraud_reports"
down_revision: str | Sequence[str] | None = "0003_add_revoked_tokens"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "fraud_reports",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("redacted_excerpt", sa.Text(), nullable=False),
        sa.Column("channel", sa.String(length=30), nullable=False),
        sa.Column("language", sa.String(length=10), nullable=False),
        sa.Column("auto_verdict", sa.String(length=40), nullable=False),
        sa.Column("risk_score", sa.Integer(), nullable=False),
        sa.Column("extracted_domains", sa.JSON(), nullable=False),
        sa.Column("detected_patterns", sa.JSON(), nullable=False),
        sa.Column("matched_scheme_slug", sa.String(length=100), nullable=True),
        sa.Column("moderation_status", sa.String(length=30), nullable=False),
        sa.Column("moderator_note", sa.Text(), nullable=True),
        sa.Column("reviewed_by_user_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(
            ["reviewed_by_user_id"],
            ["users.id"],
            name="fk_fraud_reports_reviewed_by_user_id_users",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_fraud_reports"),
    )
    op.create_index("ix_fraud_reports_moderation_status", "fraud_reports", ["moderation_status"], unique=False)
    op.create_index("ix_fraud_reports_created_at", "fraud_reports", ["created_at"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_fraud_reports_created_at", table_name="fraud_reports")
    op.drop_index("ix_fraud_reports_moderation_status", table_name="fraud_reports")
    op.drop_table("fraud_reports")
