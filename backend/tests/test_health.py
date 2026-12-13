import pytest
from fastapi.testclient import TestClient

from app.core import database
from app.main import app


@pytest.mark.parametrize("up,code,state", [(True, 200, "up"), (False, 503, "down")])
def test_health(monkeypatch, up, code, state):
    monkeypatch.setattr(database, "database_is_up", lambda: up)
    res = TestClient(app).get("/api/v1/health")
    assert res.status_code == code
    assert res.json()["data"]["database"] == state
