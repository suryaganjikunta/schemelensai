"""Add R3 application metadata, citizen records, and R4 security audit logs.

Revision ID: 0005_r3_r4_upgrades
Revises: 0004_add_fraud_reports
Create Date: 2026-12-19 20:30:00+05:30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0005_r3_r4_upgrades"
down_revision: str | Sequence[str] | None = "0004_add_fraud_reports"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    is_pg = bind.dialect.name == "postgresql"
    json_type: sa.types.TypeEngine[object] = postgresql.JSONB() if is_pg else sa.JSON()

    op.add_column("schemes", sa.Column("application_process", json_type, nullable=True))
    op.add_column("schemes", sa.Column("application_url", sa.String(length=500), nullable=True))

    op.create_table(
        "citizen_bookmarks",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("scheme_slug", sa.String(length=150), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name="fk_citizen_bookmarks_user_id_users",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["scheme_slug"],
            ["schemes.slug"],
            name="fk_citizen_bookmarks_scheme_slug_schemes",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_citizen_bookmarks"),
        sa.UniqueConstraint("user_id", "scheme_slug", name="uq_citizen_bookmarks_user_scheme"),
    )
    op.create_index("ix_citizen_bookmarks_user_id", "citizen_bookmarks", ["user_id"], unique=False)
    op.create_index("ix_citizen_bookmarks_scheme_slug", "citizen_bookmarks", ["scheme_slug"], unique=False)
    op.create_index("ix_citizen_bookmarks_created_at", "citizen_bookmarks", ["created_at"], unique=False)

    op.create_table(
        "citizen_eligibility_records",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("scheme_slug", sa.String(length=150), nullable=False),
        sa.Column("outcome", sa.String(length=40), nullable=False),
        sa.Column("is_definitive", sa.Boolean(), nullable=False),
        sa.Column("summary", sa.String(length=500), nullable=False),
        sa.Column("verified_rules_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("unverified_rules_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("missing_fields_json", json_type, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name="fk_citizen_eligibility_records_user_id_users",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["scheme_slug"],
            ["schemes.slug"],
            name="fk_citizen_eligibility_records_scheme_slug_schemes",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_citizen_eligibility_records"),
    )
    op.create_index(
        "ix_citizen_eligibility_records_user_id",
        "citizen_eligibility_records",
        ["user_id"],
        unique=False,
    )
    op.create_index(
        "ix_citizen_eligibility_records_scheme_slug",
        "citizen_eligibility_records",
        ["scheme_slug"],
        unique=False,
    )
    op.create_index(
        "ix_citizen_eligibility_records_created_at",
        "citizen_eligibility_records",
        ["created_at"],
        unique=False,
    )

    op.create_table(
        "security_audit_logs",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("timestamp", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("actor_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("actor_role", sa.String(length=24), nullable=False),
        sa.Column("action", sa.String(length=100), nullable=False),
        sa.Column("target_resource", sa.String(length=200), nullable=False),
        sa.Column("success", sa.Boolean(), nullable=False),
        sa.Column("metadata_json", json_type, nullable=False),
        sa.ForeignKeyConstraint(
            ["actor_id"],
            ["users.id"],
            name="fk_security_audit_logs_actor_id_users",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_security_audit_logs"),
    )
    op.create_index("ix_security_audit_logs_timestamp", "security_audit_logs", ["timestamp"], unique=False)
    op.create_index("ix_security_audit_logs_actor_id", "security_audit_logs", ["actor_id"], unique=False)
    op.create_index("ix_security_audit_logs_action", "security_audit_logs", ["action"], unique=False)
    op.create_index("ix_security_audit_logs_success", "security_audit_logs", ["success"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_security_audit_logs_success", table_name="security_audit_logs")
    op.drop_index("ix_security_audit_logs_action", table_name="security_audit_logs")
    op.drop_index("ix_security_audit_logs_actor_id", table_name="security_audit_logs")
    op.drop_index("ix_security_audit_logs_timestamp", table_name="security_audit_logs")
    op.drop_table("security_audit_logs")

    op.drop_index("ix_citizen_eligibility_records_created_at", table_name="citizen_eligibility_records")
    op.drop_index("ix_citizen_eligibility_records_scheme_slug", table_name="citizen_eligibility_records")
    op.drop_index("ix_citizen_eligibility_records_user_id", table_name="citizen_eligibility_records")
    op.drop_table("citizen_eligibility_records")

    op.drop_index("ix_citizen_bookmarks_created_at", table_name="citizen_bookmarks")
    op.drop_index("ix_citizen_bookmarks_scheme_slug", table_name="citizen_bookmarks")
    op.drop_index("ix_citizen_bookmarks_user_id", table_name="citizen_bookmarks")
    op.drop_table("citizen_bookmarks")

    op.drop_column("schemes", "application_url")
    op.drop_column("schemes", "application_process")
