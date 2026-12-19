import io
import json
import urllib.error
import urllib.request

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import create_engine, event
from sqlalchemy.exc import OperationalError, ProgrammingError
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core import database
from app.core.config import Settings
from app.core.database import get_db
from app.db.seed import seed_database
from app.main import create_app
from app.models import Base


def _build_seeded_client(app_settings: Settings | None = None):
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def _enable_sqlite_fks(dbapi_conn, _record):
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    with factory() as seed_session:
        seed_database(seed_session)

    app = create_app(app_settings if app_settings is not None else Settings(_env_file=None))

    def _override_get_db():
        with factory() as session:
            yield session

    app.dependency_overrides[get_db] = _override_get_db
    return engine, app


@pytest.fixture
def seeded_client():
    engine, app = _build_seeded_client()
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def test_assistant_status_default_and_secret_safety():
    default_app = create_app(Settings(_env_file=None))
    res_default = TestClient(default_app).get("/api/v1/assistant/status")
    assert res_default.status_code == 200
    assert res_default.json() == {
        "success": True,
        "data": {
            "available": True,
            "configured_provider": "fallback",
            "llm_enabled": False,
            "fallback_only": True,
            "supported_languages": ["en", "te", "hi"],
        },
    }

    configured = Settings(
        _env_file=None,
        ai_provider="gemini",
        ai_api_key=SecretStr("secret-gemini-token-123"),
        ai_base_url="https://internal-gateway.example.invalid/v1",
    )
    res_cfg = TestClient(create_app(configured)).get("/api/v1/assistant/status")
    assert res_cfg.status_code == 200
    body = res_cfg.json()
    assert body["data"]["configured_provider"] == "gemini"
    assert body["data"]["llm_enabled"] is True
    assert body["data"]["fallback_only"] is False
    assert "secret-gemini-token-123" not in res_cfg.text
    assert "internal-gateway.example.invalid" not in res_cfg.text


def test_explain_pm_kisan_and_ap_scholarship_en_and_te(seeded_client: TestClient):
    # PM-KISAN in English (VERIFIED)
    res_pm = seeded_client.post(
        "/api/v1/schemes/pm-kisan/explain",
        json={"language": "en", "focus": "benefits"},
    )
    assert res_pm.status_code == 200
    assert res_pm.headers["cache-control"] == "no-store"
    pm = res_pm.json()["data"]
    assert pm["scheme_slug"] == "pm-kisan"
    assert pm["verification_status"] == "VERIFIED"
    assert pm["mode"] == "GROUNDED_FALLBACK"
    assert len(pm["verified_requirements"]) == 10
    assert pm["unverified_items"] == []
    assert len(pm["required_documents"]) == 4
    assert len(pm["sources"]) == 3
    assert pm["eligibility_checker_path"] == "/schemes/pm-kisan"

    # AP Post-Matric Scholarship in Telugu (PARTIALLY_VERIFIED + NEEDS_REVIEW + fallback_notice)
    res_ap = seeded_client.post(
        "/api/v1/schemes/ap-post-matric-scholarship-rtf-mtf/explain",
        json={"language": "te", "focus": "overview"},
    )
    assert res_ap.status_code == 200
    assert res_ap.headers["cache-control"] == "no-store"
    ap = res_ap.json()["data"]
    assert ap["scheme_slug"] == "ap-post-matric-scholarship-rtf-mtf"
    assert ap["verification_status"] == "PARTIALLY_VERIFIED"
    assert ap["language"] == "te"
    assert "ఆంధ్రప్రదేశ్ పోస్ట్-మెట్రిక్" in ap["scheme_name"]
    assert len(ap["verified_requirements"]) == 1
    assert len(ap["unverified_items"]) == 13
    assert all("NEEDS_REVIEW" in item for item in ap["unverified_items"])
    assert ap["fallback_notice"] is not None
    assert "ఇంగ్లీష్‌లో" in ap["fallback_notice"]


def test_ask_assistant_grounded_en_and_te_and_unlisted_scheme(seeded_client: TestClient):
    # Grounded English benefits question
    res_benefits = seeded_client.post(
        "/api/v1/assistant/ask",
        json={"question": "What benefits does PM-KISAN give?", "language": "en"},
    )
    assert res_benefits.status_code == 200
    assert res_benefits.headers["cache-control"] == "no-store"
    d1 = res_benefits.json()["data"]
    assert d1["mode"] == "GROUNDED_FALLBACK"
    assert d1["redirect_to_eligibility_checker"] is False
    assert [s["slug"] for s in d1["matched_schemes"]] == ["pm-kisan"]
    assert "6,000" in d1["answer"]
    assert len(d1["sources"]) == 3

    # Grounded Telugu documents question for AP scholarship
    res_te_docs = seeded_client.post(
        "/api/v1/assistant/ask",
        json={
            "question": "ఈ స్కాలర్‌షిప్ కోసం ఏ పత్రాలు అవసరం?",
            "scheme_slug": "ap-post-matric-scholarship-rtf-mtf",
            "language": "te",
        },
    )
    assert res_te_docs.status_code == 200
    assert res_te_docs.headers["cache-control"] == "no-store"
    d2 = res_te_docs.json()["data"]
    assert d2["language"] == "te"
    assert "[VERIFIED]" in d2["answer"]
    assert "[NEEDS_REVIEW]" in d2["answer"]
    assert len(d2["unverified_warnings"]) == 1
    assert d2["fallback_notice"] is not None

    # Unlisted scheme -> honest unavailability without fabricating info
    res_unlisted = seeded_client.post(
        "/api/v1/assistant/ask",
        json={"question": "What are the income limits for Ayushman Bharat?", "language": "en"},
    )
    assert res_unlisted.status_code == 200
    d3 = res_unlisted.json()["data"]
    assert d3["matched_schemes"] == []
    assert d3["sources"] == []
    assert "No matching scheme was found" in d3["answer"]


@pytest.mark.parametrize(
    "question,language",
    [
        ("Am I eligible for PM-KISAN if I earn a pension?", "en"),
        ("నాకు ఈ పథకానికి అర్హత ఉందా?", "te"),
    ],
)
def test_ask_assistant_personal_eligibility_redirects_en_and_te(
    seeded_client: TestClient, question: str, language: str
):
    res = seeded_client.post(
        "/api/v1/assistant/ask",
        json={
            "question": question,
            "scheme_slug": "pm-kisan",
            "language": language,
        },
    )
    assert res.status_code == 200
    assert res.headers["cache-control"] == "no-store"
    data = res.json()["data"]
    assert data["mode"] == "ELIGIBILITY_REDIRECT"
    assert data["redirect_to_eligibility_checker"] is True
    assert data["eligibility_checker_paths"] == ["/schemes/pm-kisan"]


def test_assistant_unknown_scheme_404_and_invalid_inputs_422(seeded_client: TestClient):
    res_explain_404 = seeded_client.post(
        "/api/v1/schemes/does-not-exist/explain",
        json={"language": "en"},
    )
    assert res_explain_404.status_code == 404
    assert res_explain_404.json()["error"]["code"] == "not_found"

    res_ask_404 = seeded_client.post(
        "/api/v1/assistant/ask",
        json={"question": "Explain benefits", "scheme_slug": "does-not-exist"},
    )
    assert res_ask_404.status_code == 404
    assert res_ask_404.json()["error"]["code"] == "not_found"

    # Short, whitespace-only, over-long, bad enum, extra field -> 422 without echoing input
    for bad_payload in (
        {"question": "hi"},
        {"question": "   \n\t  "},
        {"question": "x" * 501},
        {"question": "Valid question?", "language": "fr"},
        {"question": "Valid question?", "unexpected_key": "sensitive-input"},
    ):
        res_422 = seeded_client.post("/api/v1/assistant/ask", json=bad_payload)
        assert res_422.status_code == 422
        assert res_422.json()["error"]["code"] == "validation_error"
        assert "sensitive-input" not in res_422.text

    res_explain_422 = seeded_client.post(
        "/api/v1/schemes/pm-kisan/explain",
        json={"focus": "invalid_focus"},
    )
    assert res_explain_422.status_code == 422
    assert res_explain_422.json()["error"]["code"] == "validation_error"


def test_assistant_database_unavailable_503_and_unexpected_error_500(monkeypatch):
    monkeypatch.setattr(database.settings, "database_url", None)
    database.get_engine.cache_clear()
    app = create_app(Settings(_env_file=None))
    client = TestClient(app, raise_server_exceptions=False)

    # /assistant/status works without DB
    assert client.get("/api/v1/assistant/status").status_code == 200

    res_ask_503 = client.post(
        "/api/v1/assistant/ask",
        json={"question": "What is PM-KISAN?"},
    )
    assert res_ask_503.status_code == 503
    assert res_ask_503.json()["error"]["code"] == "service_unavailable"

    res_explain_503 = client.post(
        "/api/v1/schemes/pm-kisan/explain",
        json={"language": "en"},
    )
    assert res_explain_503.status_code == 503
    assert res_explain_503.json()["error"]["code"] == "service_unavailable"

    class FailingConnSession:
        def scalars(self, *_args, **_kwargs):
            raise OperationalError("SELECT 1", {}, Exception("postgresql://secret@host:5432/db down"))

        def scalar(self, *_args, **_kwargs):
            raise OperationalError("SELECT 1", {}, Exception("postgresql://secret@host:5432/db down"))

    app.dependency_overrides[get_db] = lambda: FailingConnSession()
    res_op = client.post("/api/v1/assistant/ask", json={"question": "What is PM-KISAN?"})
    assert res_op.status_code == 503
    assert "secret" not in res_op.text

    class FailingQuerySession:
        def scalars(self, *_args, **_kwargs):
            raise ProgrammingError("SELECT bad_col", {}, Exception("column bad_col missing"))

        def scalar(self, *_args, **_kwargs):
            raise ProgrammingError("SELECT bad_col", {}, Exception("column bad_col missing"))

    app.dependency_overrides[get_db] = lambda: FailingQuerySession()
    res_prog = client.post("/api/v1/schemes/pm-kisan/explain", json={"language": "en"})
    assert res_prog.status_code == 500
    assert res_prog.json()["error"]["code"] == "internal_error"
    assert "bad_col" not in res_prog.text

    app.dependency_overrides.clear()
    database.get_engine.cache_clear()


def test_assistant_external_provider_failure_falls_back_safely_over_http(monkeypatch):
    def _raise_rate_limit(*_args, **_kwargs):
        raise urllib.error.HTTPError(
            url="https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent",
            code=429,
            msg="Too Many Requests",
            hdrs={},  # type: ignore[arg-type]
            fp=io.BytesIO(json.dumps({"error": "rate_limit"}).encode("utf-8")),
        )

    monkeypatch.setattr(urllib.request, "urlopen", _raise_rate_limit)

    configured = Settings(
        _env_file=None,
        ai_provider="gemini",
        ai_api_key=SecretStr("api-secret-leak-check"),
    )
    engine, app = _build_seeded_client(configured)
    client = TestClient(app)
    try:
        res_ask = client.post(
            "/api/v1/assistant/ask",
            json={"question": "What benefits does PM-KISAN provide?", "scheme_slug": "pm-kisan"},
        )
        assert res_ask.status_code == 200
        assert res_ask.headers["cache-control"] == "no-store"
        ask_data = res_ask.json()["data"]
        assert ask_data["mode"] == "GROUNDED_FALLBACK"
        assert ask_data["fallback_notice"] is not None
        assert "api-secret-leak-check" not in res_ask.text

        res_explain = client.post(
            "/api/v1/schemes/pm-kisan/explain",
            json={"language": "en", "focus": "overview"},
        )
        assert res_explain.status_code == 200
        assert res_explain.headers["cache-control"] == "no-store"
        explain_data = res_explain.json()["data"]
        assert explain_data["mode"] == "GROUNDED_FALLBACK"
        assert explain_data["fallback_notice"] is not None
        assert "api-secret-leak-check" not in res_explain.text
    finally:
        app.dependency_overrides.clear()
        engine.dispose()
