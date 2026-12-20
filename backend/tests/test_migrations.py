"""Migration structure tests (always run) plus Alembic SQL generation tests (when installed)."""

from __future__ import annotations

import ast
import importlib.util
import io
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parent.parent
MIGRATIONS_DIR = BACKEND_DIR / "migrations"
VERSIONS_DIR = MIGRATIONS_DIR / "versions"

_ALEMBIC_SPEC = importlib.util.find_spec("alembic")
_HAS_ALEMBIC = False
if _ALEMBIC_SPEC is not None and _ALEMBIC_SPEC.origin is not None:
    try:
        from alembic import command
        from alembic.config import Config
        from alembic.script import ScriptDirectory

        _HAS_ALEMBIC = True
    except ImportError:
        _HAS_ALEMBIC = False


def _alembic_config(output_buffer: io.StringIO | None = None):
    cfg = Config(str(BACKEND_DIR / "alembic.ini"), stdout=output_buffer)
    cfg.set_main_option("script_location", str(MIGRATIONS_DIR))
    return cfg


def _extract_revision_metadata(path: Path) -> dict[str, object]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    meta: dict[str, object] = {"functions": set(), "source": path.read_text(encoding="utf-8")}
    for node in tree.body:
        if isinstance(node, ast.FunctionDef):
            meta["functions"].add(node.name)  # type: ignore[union-attr]
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            if node.target.id in {"revision", "down_revision"} and node.value is not None:
                meta[node.target.id] = ast.literal_eval(node.value)
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id in {"revision", "down_revision"}:
                    meta[target.id] = ast.literal_eval(node.value)
    return meta


def test_alembic_import_not_shadowed_and_ini_uses_migrations():
    # Prevents local directory `backend/alembic/` from shadowing the real `alembic` package.
    assert not (BACKEND_DIR / "alembic").exists(), "backend/alembic/ shadows the alembic package."
    assert MIGRATIONS_DIR.is_dir()
    assert (MIGRATIONS_DIR / "env.py").is_file()
    ini_text = (BACKEND_DIR / "alembic.ini").read_text(encoding="utf-8")
    assert "script_location = migrations" in ini_text


def test_migration_revision_chain_is_linear_and_reversible():
    files = sorted(VERSIONS_DIR.glob("*.py"))
    assert len(files) >= 3

    revisions: dict[str, object] = {}
    referenced_parents: set[str] = set()
    sources: dict[str, str] = {}

    for path in files:
        meta = _extract_revision_metadata(path)
        rev = meta.get("revision")
        down_rev = meta.get("down_revision")
        funcs = meta["functions"]
        assert isinstance(rev, str) and rev
        assert rev not in revisions, f"Duplicate revision id: {rev}"
        assert {"upgrade", "downgrade"}.issubset(funcs), f"{path.name} missing upgrade/downgrade."
        revisions[rev] = down_rev
        sources[rev] = str(meta["source"])
        if isinstance(down_rev, str):
            referenced_parents.add(down_rev)

    roots = [rev for rev, parent in revisions.items() if parent is None]
    heads = [rev for rev in revisions if rev not in referenced_parents]
    assert roots == ["0001_initial_scheme_schema"]
    assert heads == ["0006_admin_dashboard_telemetry"]
    assert revisions["0002_add_users_and_audit_logs"] == "0001_initial_scheme_schema"
    assert revisions["0003_add_revoked_tokens"] == "0002_add_users_and_audit_logs"
    assert revisions["0004_add_fraud_reports"] == "0003_add_revoked_tokens"
    assert revisions["0005_r3_r4_upgrades"] == "0004_add_fraud_reports"
    assert revisions["0006_admin_dashboard_telemetry"] == "0005_r3_r4_upgrades"

    # Key DDL invariants across the migration chain.
    assert "scheme_categories" in sources["0001_initial_scheme_schema"]
    assert "schemes" in sources["0001_initial_scheme_schema"]
    assert "eligibility_rules" in sources["0001_initial_scheme_schema"]
    assert "users" in sources["0002_add_users_and_audit_logs"]
    assert "admin_audit_logs" in sources["0002_add_users_and_audit_logs"]
    assert "revoked_tokens" in sources["0003_add_revoked_tokens"]
    assert "fraud_reports" in sources["0004_add_fraud_reports"]
    assert "application_process" in sources["0005_r3_r4_upgrades"]
    assert "application_url" in sources["0005_r3_r4_upgrades"]
    assert "citizen_bookmarks" in sources["0005_r3_r4_upgrades"]
    assert "citizen_eligibility_records" in sources["0005_r3_r4_upgrades"]
    assert "security_audit_logs" in sources["0005_r3_r4_upgrades"]
    assert "verification_events" in sources["0006_admin_dashboard_telemetry"]
    assert "eligibility_events" in sources["0006_admin_dashboard_telemetry"]


@pytest.mark.skipif(not _HAS_ALEMBIC, reason="alembic package is not installed in this offline venv.")
def test_alembic_has_single_head():
    script = ScriptDirectory.from_config(_alembic_config())
    assert script.get_heads() == ["0006_admin_dashboard_telemetry"]


@pytest.mark.skipif(not _HAS_ALEMBIC, reason="alembic package is not installed in this offline venv.")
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
        "CREATE TABLE users",
        "CREATE TABLE admin_audit_logs",
        "CREATE TABLE revoked_tokens",
        "CREATE TABLE fraud_reports",
        "CREATE TABLE citizen_bookmarks",
        "CREATE TABLE citizen_eligibility_records",
        "CREATE TABLE security_audit_logs",
        "CREATE TABLE verification_events",
        "CREATE TABLE eligibility_events",
        "application_process",
        "application_url",
        "JSONB",
        "ck_schemes_government_level_state_code",
    ):
        assert expected in upgrade_sql, f"Missing expected DDL fragment: {expected}"

    downgrade_buf = io.StringIO()
    command.downgrade(_alembic_config(downgrade_buf), "head:base", sql=True)
    downgrade_sql = downgrade_buf.getvalue()
    assert "DROP TABLE eligibility_events" in downgrade_sql
    assert "DROP TABLE verification_events" in downgrade_sql
    assert "DROP TABLE security_audit_logs" in downgrade_sql
    assert "DROP TABLE citizen_eligibility_records" in downgrade_sql
    assert "DROP TABLE citizen_bookmarks" in downgrade_sql
    assert "DROP TABLE fraud_reports" in downgrade_sql
    assert "DROP TABLE revoked_tokens" in downgrade_sql
    assert "DROP TABLE admin_audit_logs" in downgrade_sql
    assert "DROP TABLE users" in downgrade_sql
    assert "DROP TABLE required_documents" in downgrade_sql
    assert "DROP TABLE scheme_categories" in downgrade_sql
    assert "DROP TYPE government_level" in downgrade_sql
