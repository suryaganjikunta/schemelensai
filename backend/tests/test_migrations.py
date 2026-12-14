import io
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory

BACKEND_DIR = Path(__file__).resolve().parent.parent


def _alembic_config(output_buffer: io.StringIO | None = None) -> Config:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"), stdout=output_buffer)
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    return cfg


def test_alembic_has_single_head():
    script = ScriptDirectory.from_config(_alembic_config())
    heads = script.get_heads()
    assert heads == ["0001_initial_scheme_schema"]


def test_alembic_offline_postgresql_upgrade_and_downgrade_sql():
    upgrade_buf = io.StringIO()
    command.upgrade(_alembic_config(upgrade_buf), "head", sql=True)
    upgrade_sql = upgrade_buf.getvalue()

    for expected in (
        "CREATE TYPE government_level AS ENUM",
        "CREATE TYPE verification_status AS ENUM",
        "CREATE TYPE rule_operator AS ENUM",
        "CREATE TYPE review_status AS ENUM",
        "CREATE TABLE scheme_categories",
        "CREATE TABLE schemes",
        "CREATE TABLE scheme_sources",
        "CREATE TABLE eligibility_rules",
        "CREATE TABLE required_documents",
        "JSONB",
        "ck_schemes_government_level_state_code",
    ):
        assert expected in upgrade_sql, f"Missing expected DDL fragment: {expected}"

    downgrade_buf = io.StringIO()
    command.downgrade(_alembic_config(downgrade_buf), "head:base", sql=True)
    downgrade_sql = downgrade_buf.getvalue()
    assert "DROP TABLE required_documents" in downgrade_sql
    assert "DROP TABLE scheme_categories" in downgrade_sql
    assert "DROP TYPE government_level" in downgrade_sql
