from fastapi.testclient import TestClient

from app.main import app, create_app

client = TestClient(app)


def test_unknown_route_returns_404_envelope():
    res = client.get("/api/v1/does-not-exist")
    assert res.status_code == 404
    assert res.json() == {
        "success": False,
        "error": {"code": "not_found", "message": "Not Found", "details": None},
    }


def test_wrong_method_returns_405_envelope():
    res = client.post("/api/v1/health")
    assert res.status_code == 405
    assert res.json()["error"]["code"] == "method_not_allowed"
    assert "GET" in res.headers["allow"]


def test_validation_error_returns_422_envelope_without_input():
    test_app = create_app()

    @test_app.get("/items/{item_id}")
    def read_item(item_id: int):
        return {"id": item_id}

    res = TestClient(test_app).get("/items/not-a-number")
    body = res.json()
    assert res.status_code == 422
    assert body["success"] is False
    assert body["error"]["code"] == "validation_error"
    assert body["error"]["details"][0]["loc"] == ["path", "item_id"]
    assert "input" not in body["error"]["details"][0]
    assert "not-a-number" not in res.text


def test_unhandled_error_returns_generic_500():
    test_app = create_app()

    @test_app.get("/boom")
    def boom():
        raise RuntimeError("internal secret detail")

    res = TestClient(test_app, raise_server_exceptions=False).get("/boom")
    assert res.status_code == 500
    assert res.json() == {
        "success": False,
        "error": {"code": "internal_error", "message": "An unexpected error occurred", "details": None},
    }
    assert "internal secret detail" not in res.text
