import uuid
from pathlib import Path

import pytest
from pydantic import SecretStr, ValidationError
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core import database
from app.core.config import Settings
from app.db.bootstrap_sqlite import bootstrap_sqlite_database, sqlite_url_for_path
from app.models import (
    EligibilityRule,
    GovernmentLevel,
    RequiredDocument,
    ReviewStatus,
    RuleOperator,
    Scheme,
    SchemeCategory,
    SchemeSource,
    VerificationStatus,
)


def test_sqlite_engine_creation_and_health_in_development(monkeypatch, tmp_path: Path):
    db_file = tmp_path / "dev.db"
    db_url = sqlite_url_for_path(db_file)
    captured: list[tuple[tuple[object, ...], dict[str, object]]] = []
    real_create_engine = database.create_engine

    def _spy_create_engine(*args, **kwargs):
        captured.append((args, kwargs))
        return real_create_engine(*args, **kwargs)

    monkeypatch.setattr(database, "create_engine", _spy_create_engine)
    monkeypatch.setattr(database.settings, "app_env", "development")
    monkeypatch.setattr(database.settings, "database_url", SecretStr(db_url))
    database.get_engine.cache_clear()
    try:
        assert database.database_is_up() is True
        assert len(captured) == 1
        args, kwargs = captured[0]
        assert args == (db_url,)
        assert kwargs["pool_pre_ping"] is True
        assert kwargs["connect_args"] == {"check_same_thread": False, "timeout": 3}
        assert "poolclass" not in kwargs
    finally:
        engine = database.get_engine()
        if engine is not None:
            engine.dispose()
        database.get_engine.cache_clear()


def test_sqlite_in_memory_uses_static_pool():
    engine = database.create_configured_engine("sqlite+pysqlite:///:memory:", app_env="development")
    try:
        assert isinstance(engine.pool, StaticPool)
    finally:
        engine.dispose()


def test_sqlite_engine_enforces_foreign_keys(tmp_path: Path):
    db_url = sqlite_url_for_path(tmp_path / "fk_check.db")
    engine = database.create_configured_engine(db_url, app_env="development")
    try:
        with engine.connect() as conn:
            fk_enabled = conn.execute(text("PRAGMA foreign_keys")).scalar_one()
        assert fk_enabled == 1

        database.Base.metadata.create_all(engine)
        factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
        with factory() as session:
            cat = SchemeCategory(
                slug="agriculture",
                name={"en": "Agriculture", "te": None},
                description=None,
            )
            session.add(cat)
            session.flush()
            scheme = Scheme(
                slug="fk-test-scheme",
                category_id=cat.id,
                government_level=GovernmentLevel.CENTRAL,
                state_code=None,
                department={"en": "Ministry", "te": None},
                name={"en": "FK Test", "te": None},
                short_description={"en": "Test", "te": None},
            )
            session.add(scheme)
            session.flush()
            session.add(
                EligibilityRule(
                    scheme_id=scheme.id,
                    source_id=uuid.uuid4(),
                    rule_key="bad-fk-rule",
                    field_name="age",
                    operator=RuleOperator.GTE,
                    rule_value={"min": 18},
                    description={"en": "Age >= 18", "te": None},
                )
            )
            with pytest.raises(IntegrityError):
                session.commit()
            session.rollback()
    finally:
        engine.dispose()


@pytest.mark.parametrize(
    "sqlite_url",
    [
        "sqlite+pysqlite:///./.local_dev.db",
        "sqlite:///:memory:",
        "  SQLITE:///tmp/dev.db",
    ],
)
def test_sqlite_rejected_in_production_settings_and_engine(monkeypatch, sqlite_url: str):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("DATABASE_URL", sqlite_url)
    with pytest.raises(ValidationError, match="only permitted in development"):
        Settings(_env_file=None)

    with pytest.raises(ValueError, match="only permitted in development"):
        database.create_configured_engine(sqlite_url, app_env="production")

    monkeypatch.setattr(database.settings, "app_env", "production")
    monkeypatch.setattr(database.settings, "database_url", SecretStr(sqlite_url))
    database.get_engine.cache_clear()
    try:
        with pytest.raises(ValueError, match="only permitted in development"):
            database.get_engine()
    finally:
        database.get_engine.cache_clear()


@pytest.mark.parametrize("app_env", ["development", "production"])
def test_postgresql_engine_configuration_preserved(monkeypatch, app_env: str):
    pg_url = "postgresql+psycopg://user:secret@localhost:5432/schemeproof"
    captured: list[tuple[tuple[object, ...], dict[str, object]]] = []

    def _fake_create_engine(*args, **kwargs):
        captured.append((args, kwargs))
        return object()

    monkeypatch.setattr(database, "create_engine", _fake_create_engine)
    monkeypatch.setattr(database.settings, "app_env", app_env)
    monkeypatch.setattr(database.settings, "database_url", SecretStr(pg_url))
    database.get_engine.cache_clear()
    try:
        database.get_engine()
        assert len(captured) == 1
        args, kwargs = captured[0]
        assert args == (pg_url,)
        assert kwargs == {
            "pool_pre_ping": True,
            "connect_args": {"connect_timeout": 3},
        }
    finally:
        database.get_engine.cache_clear()


def test_bootstrap_sqlite_idempotent_and_preserves_existing_data(tmp_path: Path):
    db_file = tmp_path / ".local_dev.db"
    first = bootstrap_sqlite_database(db_file, app_env="development")
    assert first.existed is False
    assert first.db_path == db_file.resolve()
    assert first.summary.categories == 8
    assert first.summary.schemes == 21
    assert first.summary.sources >= 35
    assert first.summary.eligibility_rules >= 60
    assert first.summary.required_documents >= 40

    # Insert an extra category to verify re-running bootstrap preserves existing rows.
    engine = database.create_configured_engine(first.database_url, app_env="development")
    try:
        factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
        with factory() as session:
            session.add(
                SchemeCategory(
                    slug="custom-preserved",
                    name={"en": "Custom Preserved", "te": None},
                    description=None,
                )
            )
            session.commit()
    finally:
        engine.dispose()

    second = bootstrap_sqlite_database(db_file, app_env="development")
    assert second.existed is True
    assert second.summary == first.summary

    verify_engine = database.create_configured_engine(second.database_url, app_env="development")
    try:
        factory = sessionmaker(bind=verify_engine, autoflush=False, expire_on_commit=False)
        with factory() as session:
            assert session.scalar(select(func.count()).select_from(SchemeCategory)) == 9
            assert session.scalar(select(SchemeCategory).where(SchemeCategory.slug == "custom-preserved")) is not None
            assert session.scalar(select(func.count()).select_from(Scheme)) == 21
            assert session.scalar(select(func.count()).select_from(SchemeSource)) == first.summary.sources
            assert session.scalar(select(func.count()).select_from(EligibilityRule)) == first.summary.eligibility_rules
            assert session.scalar(select(func.count()).select_from(RequiredDocument)) == first.summary.required_documents

            pm_kisan = session.scalar(select(Scheme).where(Scheme.slug == "pm-kisan"))
            assert pm_kisan is not None
            assert pm_kisan.verification_status == VerificationStatus.VERIFIED
            assert len(pm_kisan.eligibility_rules) == 10
            assert all(r.review_status == ReviewStatus.VERIFIED for r in pm_kisan.eligibility_rules)

            ap = session.scalar(select(Scheme).where(Scheme.slug == "ap-post-matric-scholarship-rtf-mtf"))
            assert ap is not None
            assert ap.verification_status == VerificationStatus.PARTIALLY_VERIFIED
            assert sum(1 for r in ap.eligibility_rules if r.review_status == ReviewStatus.VERIFIED) == 1
            assert sum(1 for r in ap.eligibility_rules if r.review_status == ReviewStatus.NEEDS_REVIEW) == 8
    finally:
        verify_engine.dispose()


def test_bootstrap_sqlite_rejects_production_and_invalid_existing_file(tmp_path: Path):
    prod_db = tmp_path / "prod_disallowed.db"
    with pytest.raises(RuntimeError, match="development only"):
        bootstrap_sqlite_database(prod_db, app_env="production")
    assert not prod_db.exists()

    bad_file = tmp_path / "not_a_db.db"
    bad_file.write_bytes(b"not sqlite content")
    with pytest.raises(ValueError, match="not a valid SQLite 3 database"):
        bootstrap_sqlite_database(bad_file, app_env="development")
    assert bad_file.read_bytes() == b"not sqlite content"
