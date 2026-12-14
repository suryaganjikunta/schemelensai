import pytest
from fastapi.testclient import TestClient

from app.core import database
from app.core.config import Settings
from app.main import create_app

ALLOWED = "http://localhost:3000"
BLOCKED = "http://evil.example"


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(database, "database_is_up", lambda: True)
    return TestClient(create_app(Settings(_env_file=None, cors_origins=ALLOWED)))


def preflight(client, origin, method="GET"):
    return client.options(
        "/api/v1/health",
        headers={"Origin": origin, "Access-Control-Request-Method": method},
    )


def test_preflight_from_allowed_origin(client):
    res = preflight(client, ALLOWED)
    assert res.status_code == 200
    assert res.headers["access-control-allow-origin"] == ALLOWED
    assert "access-control-allow-credentials" not in res.headers


def test_get_from_allowed_origin_has_cors_header(client):
    res = client.get("/api/v1/health", headers={"Origin": ALLOWED})
    assert res.status_code == 200
    assert res.headers["access-control-allow-origin"] == ALLOWED


def test_preflight_from_blocked_origin_is_refused(client):
    res = preflight(client, BLOCKED)
    assert res.status_code == 400
    assert "access-control-allow-origin" not in res.headers


def test_get_from_blocked_origin_has_no_cors_header(client):
    res = client.get("/api/v1/health", headers={"Origin": BLOCKED})
    assert "access-control-allow-origin" not in res.headers


def test_preflight_for_disallowed_method_is_refused(client):
    res = preflight(client, ALLOWED, method="DELETE")
    assert res.status_code == 400


def test_preflight_post_from_allowed_origin(client):
    res = client.options(
        "/api/v1/schemes/pm-kisan/eligibility",
        headers={"Origin": ALLOWED, "Access-Control-Request-Method": "POST"},
    )
    assert res.status_code == 200
    assert res.headers["access-control-allow-origin"] == ALLOWED
    assert "access-control-allow-credentials" not in res.headers
