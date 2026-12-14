import pytest
from pydantic import ValidationError

from app.core import database
from app.core.config import Settings

ENV_VARS = ("APP_ENV", "DATABASE_URL", "CORS_ORIGINS")


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for name in ENV_VARS:
        monkeypatch.delenv(name, raising=False)


def test_defaults_without_environment():
    s = Settings(_env_file=None)
    assert s.app_env == "development"
    assert s.database_url is None
    assert s.cors_origins == ["http://localhost:3000"]


def test_cors_origins_parsed_from_comma_separated_string(monkeypatch):
    monkeypatch.setenv("CORS_ORIGINS", "http://localhost:3000, https://app.example.com/ ,")
    s = Settings(_env_file=None)
    assert s.cors_origins == ["http://localhost:3000", "https://app.example.com"]


def test_wildcard_cors_rejected_in_production(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("CORS_ORIGINS", "*")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_invalid_app_env_rejected(monkeypatch):
    monkeypatch.setenv("APP_ENV", "staging")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_database_url_is_never_shown(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://user:supersecret@db:5432/app")
    s = Settings(_env_file=None)
    assert s.database_url is not None
    assert s.database_url.get_secret_value().endswith("@db:5432/app")
    assert "supersecret" not in repr(s)
    assert "supersecret" not in str(s.model_dump())


def test_database_down_without_url_does_not_connect(monkeypatch):
    calls = []
    monkeypatch.setattr(database.settings, "database_url", None)
    monkeypatch.setattr(database, "create_engine", lambda *args, **kwargs: calls.append(args))
    database.get_engine.cache_clear()
    try:
        assert database.database_is_up() is False
        assert calls == []
    finally:
        database.get_engine.cache_clear()
