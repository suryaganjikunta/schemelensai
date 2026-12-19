"""Initial SchemeProof AI PostgreSQL schema.

Revision ID: 0001_initial_scheme_schema
Revises:
Create Date: 2026-12-14 22:25:00+05:30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001_initial_scheme_schema"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

government_level_enum = postgresql.ENUM("CENTRAL", "STATE", name="government_level", create_type=False)
verification_status_enum = postgresql.ENUM(
    "VERIFIED",
    "PARTIALLY_VERIFIED",
    "UNVERIFIED",
    "OUTDATED",
    name="verification_status",
    create_type=False,
)
rule_operator_enum = postgresql.ENUM(
    "EQ",
    "NEQ",
    "LT",
    "LTE",
    "GT",
    "GTE",
    "IN",
    "NOT_IN",
    "BETWEEN",
    "EXISTS",
    "CUSTOM",
    name="rule_operator",
    create_type=False,
)
review_status_enum = postgresql.ENUM(
    "VERIFIED",
    "NEEDS_REVIEW",
    "OUTDATED",
    name="review_status",
    create_type=False,
)


def upgrade() -> None:
    bind = op.get_bind()
    government_level_enum.create(bind, checkfirst=True)
    verification_status_enum.create(bind, checkfirst=True)
    rule_operator_enum.create(bind, checkfirst=True)
    review_status_enum.create(bind, checkfirst=True)

    op.create_table(
        "scheme_categories",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("slug", sa.String(length=100), nullable=False),
        sa.Column("name", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("description", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_scheme_categories"),
        sa.UniqueConstraint("slug", name="uq_scheme_categories_slug"),
    )
    op.create_index("ix_scheme_categories_slug", "scheme_categories", ["slug"], unique=True)

    op.create_table(
        "schemes",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("slug", sa.String(length=150), nullable=False),
        sa.Column("category_id", sa.Uuid(), nullable=False),
        sa.Column("government_level", government_level_enum, nullable=False),
        sa.Column("state_code", sa.String(length=10), nullable=True),
        sa.Column("department", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("name", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("short_description", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("benefit_summary", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("official_url", sa.String(length=500), nullable=True),
        sa.Column(
            "verification_status",
            verification_status_enum,
            nullable=False,
            server_default="UNVERIFIED",
        ),
        sa.Column("last_verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "(government_level = 'CENTRAL' AND state_code IS NULL) "
            "OR (government_level = 'STATE' AND state_code IS NOT NULL)",
            name="ck_schemes_government_level_state_code",
        ),
        sa.ForeignKeyConstraint(
            ["category_id"],
            ["scheme_categories.id"],
            name="fk_schemes_category_id_scheme_categories",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_schemes"),
        sa.UniqueConstraint("slug", name="uq_schemes_slug"),
    )
    op.create_index("ix_schemes_slug", "schemes", ["slug"], unique=True)
    op.create_index("ix_schemes_category_id", "schemes", ["category_id"], unique=False)
    op.create_index("ix_schemes_government_level", "schemes", ["government_level"], unique=False)
    op.create_index("ix_schemes_state_code", "schemes", ["state_code"], unique=False)
    op.create_index("ix_schemes_verification_status", "schemes", ["verification_status"], unique=False)
    op.create_index("ix_schemes_is_active", "schemes", ["is_active"], unique=False)

    op.create_table(
        "scheme_sources",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("scheme_id", sa.Uuid(), nullable=False),
        sa.Column("source_key", sa.String(length=100), nullable=False),
        sa.Column("title", sa.String(length=300), nullable=False),
        sa.Column("url", sa.String(length=1000), nullable=False),
        sa.Column("authority", sa.String(length=250), nullable=False),
        sa.Column("document_type", sa.String(length=50), nullable=False),
        sa.Column("published_date", sa.Date(), nullable=True),
        sa.Column("accessed_at", sa.Date(), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["scheme_id"],
            ["schemes.id"],
            name="fk_scheme_sources_scheme_id_schemes",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_scheme_sources"),
        sa.UniqueConstraint("scheme_id", "source_key", name="uq_scheme_sources_scheme_key"),
    )
    op.create_index("ix_scheme_sources_scheme_id", "scheme_sources", ["scheme_id"], unique=False)

    op.create_table(
        "eligibility_rules",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("scheme_id", sa.Uuid(), nullable=False),
        sa.Column("source_id", sa.Uuid(), nullable=False),
        sa.Column("rule_key", sa.String(length=100), nullable=False),
        sa.Column("field_name", sa.String(length=100), nullable=False),
        sa.Column("operator", rule_operator_enum, nullable=False),
        sa.Column("rule_value", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("description", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("is_mandatory", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("is_exclusion", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column(
            "review_status",
            review_status_enum,
            nullable=False,
            server_default="NEEDS_REVIEW",
        ),
        sa.Column("source_excerpt", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["scheme_id"],
            ["schemes.id"],
            name="fk_eligibility_rules_scheme_id_schemes",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["source_id"],
            ["scheme_sources.id"],
            name="fk_eligibility_rules_source_id_scheme_sources",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_eligibility_rules"),
        sa.UniqueConstraint("scheme_id", "rule_key", name="uq_eligibility_rules_scheme_key"),
    )
    op.create_index("ix_eligibility_rules_scheme_id", "eligibility_rules", ["scheme_id"], unique=False)
    op.create_index("ix_eligibility_rules_source_id", "eligibility_rules", ["source_id"], unique=False)
    op.create_index("ix_eligibility_rules_review_status", "eligibility_rules", ["review_status"], unique=False)

    op.create_table(
        "required_documents",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("scheme_id", sa.Uuid(), nullable=False),
        sa.Column("source_id", sa.Uuid(), nullable=False),
        sa.Column("document_key", sa.String(length=100), nullable=False),
        sa.Column("name", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("description", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("is_mandatory", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column(
            "review_status",
            review_status_enum,
            nullable=False,
            server_default="NEEDS_REVIEW",
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["scheme_id"],
            ["schemes.id"],
            name="fk_required_documents_scheme_id_schemes",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["source_id"],
            ["scheme_sources.id"],
            name="fk_required_documents_source_id_scheme_sources",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_required_documents"),
        sa.UniqueConstraint("scheme_id", "document_key", name="uq_required_documents_scheme_key"),
    )
    op.create_index("ix_required_documents_scheme_id", "required_documents", ["scheme_id"], unique=False)
    op.create_index("ix_required_documents_source_id", "required_documents", ["source_id"], unique=False)
    op.create_index("ix_required_documents_review_status", "required_documents", ["review_status"], unique=False)


def downgrade() -> None:
    op.drop_table("required_documents")
    op.drop_table("eligibility_rules")
    op.drop_table("scheme_sources")
    op.drop_table("schemes")
    op.drop_table("scheme_categories")

    bind = op.get_bind()
    review_status_enum.drop(bind, checkfirst=True)
    rule_operator_enum.drop(bind, checkfirst=True)
    verification_status_enum.drop(bind, checkfirst=True)
    government_level_enum.drop(bind, checkfirst=True)
