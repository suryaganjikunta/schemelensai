import pytest
from fastapi.testclient import TestClient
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


@pytest.fixture
def seeded_client():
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

    app = create_app(Settings(_env_file=None))

    def _override_get_db():
        with factory() as session:
            yield session

    app.dependency_overrides[get_db] = _override_get_db
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def test_list_categories_returns_seeded_categories(seeded_client: TestClient):
    res = seeded_client.get("/api/v1/categories")
    assert res.status_code == 200
    body = res.json()
    assert body["success"] is True
    assert body["data"]["total"] == 8

    items = body["data"]["items"]
    by_slug = {item["slug"]: item for item in items}
    assert "agriculture" in by_slug
    assert "education-scholarships" in by_slug
    assert by_slug["agriculture"]["name"]["te"] == "వ్యవసాయం మరియు రైతు సంక్షేమం"
    assert by_slug["agriculture"]["scheme_count"] == 2
    assert by_slug["education-scholarships"]["scheme_count"] == 2


def test_list_schemes_filters_and_search(seeded_client: TestClient):
    res_all = seeded_client.get("/api/v1/schemes", params={"limit": 50})
    assert res_all.status_code == 200
    data = res_all.json()["data"]
    assert data["total"] == 21
    all_slugs = {s["slug"] for s in data["items"]}
    assert {"ap-post-matric-scholarship-rtf-mtf", "pm-kisan", "pmjdy", "mgnrega"}.issubset(all_slugs)

    # Filter by government_level=CENTRAL
    res_central = seeded_client.get("/api/v1/schemes", params={"government_level": "CENTRAL"})
    assert res_central.status_code == 200
    central_data = res_central.json()["data"]
    assert central_data["total"] == 13
    assert "pm-kisan" in {s["slug"] for s in central_data["items"]}

    # Filter by state_code (case-insensitive)
    res_state = seeded_client.get("/api/v1/schemes", params={"state_code": "ap"})
    assert res_state.status_code == 200
    ap_data = res_state.json()["data"]
    assert ap_data["total"] == 8
    ap_by_slug = {s["slug"]: s for s in ap_data["items"]}
    ap_pms = ap_by_slug["ap-post-matric-scholarship-rtf-mtf"]
    assert ap_pms["verification_status"] == "PARTIALLY_VERIFIED"
    assert ap_pms["verified_rules_count"] == 1
    assert ap_pms["unverified_rules_count"] == 8

    # Filter by category & verification_status
    res_cat = seeded_client.get(
        "/api/v1/schemes",
        params={"category": "agriculture", "verification_status": "VERIFIED"},
    )
    assert res_cat.status_code == 200
    assert [s["slug"] for s in res_cat.json()["data"]["items"]] == ["pm-kisan"]
    assert res_cat.json()["data"]["items"][0]["verified_rules_count"] == 10

    # Search by Telugu or English text
    res_search = seeded_client.get("/api/v1/schemes", params={"search": "కిసాన్"})
    assert res_search.status_code == 200
    assert [s["slug"] for s in res_search.json()["data"]["items"]] == ["pm-kisan"]

    # Invalid enum filter -> 422 envelope
    res_bad = seeded_client.get("/api/v1/schemes", params={"government_level": "MUNICIPAL"})
    assert res_bad.status_code == 422
    assert res_bad.json()["success"] is False
    assert res_bad.json()["error"]["code"] == "validation_error"


def test_list_schemes_pagination(seeded_client: TestClient):
    page1 = seeded_client.get("/api/v1/schemes", params={"limit": 1, "offset": 0})
    page2 = seeded_client.get("/api/v1/schemes", params={"limit": 1, "offset": 1})
    assert page1.status_code == 200
    assert page2.status_code == 200
    assert page1.json()["data"]["total"] == 21
    assert len(page1.json()["data"]["items"]) == 1
    assert len(page2.json()["data"]["items"]) == 1
    assert page1.json()["data"]["items"][0]["slug"] != page2.json()["data"]["items"][0]["slug"]

    # Out-of-bounds pagination params -> 422
    assert seeded_client.get("/api/v1/schemes", params={"limit": 0}).status_code == 422
    assert seeded_client.get("/api/v1/schemes", params={"limit": 101}).status_code == 422
    assert seeded_client.get("/api/v1/schemes", params={"offset": -1}).status_code == 422


def test_get_scheme_details_pm_kisan_and_ap_scholarship(seeded_client: TestClient):
    res_pm = seeded_client.get("/api/v1/schemes/pm-kisan")
    assert res_pm.status_code == 200
    pm = res_pm.json()["data"]
    assert pm["verification_status"] == "VERIFIED"
    assert pm["government_level"] == "CENTRAL"
    assert pm["state_code"] is None
    assert len(pm["sources"]) == 3
    assert len(pm["eligibility_rules"]) == 10
    assert len(pm["required_documents"]) == 4
    assert "aadhaar_ekyc_completed" in pm["required_fields"]
    assert "aadhaar_seeded_bank_account" in pm["required_fields"]

    # AP scholarship preserves PARTIALLY_VERIFIED and all NEEDS_REVIEW markers
    res_ap = seeded_client.get("/api/v1/schemes/ap-post-matric-scholarship-rtf-mtf")
    assert res_ap.status_code == 200
    ap = res_ap.json()["data"]
    assert ap["verification_status"] == "PARTIALLY_VERIFIED"
    assert ap["government_level"] == "STATE"
    assert ap["state_code"] == "AP"
    assert ap["required_fields"] == ["domicile_state"]
    assert sum(1 for r in ap["eligibility_rules"] if r["review_status"] == "NEEDS_REVIEW") == 8
    assert sum(1 for d in ap["required_documents"] if d["review_status"] == "NEEDS_REVIEW") == 5


def test_get_unknown_scheme_returns_404(seeded_client: TestClient):
    res = seeded_client.get("/api/v1/schemes/does-not-exist")
    assert res.status_code == 404
    assert res.json() == {
        "success": False,
        "error": {
            "code": "not_found",
            "message": "Scheme 'does-not-exist' not found",
            "details": None,
        },
    }


def test_database_unavailable_and_sqlalchemy_errors(monkeypatch):
    # 1. Unconfigured DATABASE_URL -> 503 service_unavailable
    monkeypatch.setattr(database.settings, "database_url", None)
    database.get_engine.cache_clear()
    app = create_app(Settings(_env_file=None))
    client = TestClient(app, raise_server_exceptions=False)

    for path in ("/api/v1/categories", "/api/v1/schemes", "/api/v1/schemes/pm-kisan"):
        res = client.get(path)
        assert res.status_code == 503
        assert res.json() == {
            "success": False,
            "error": {
                "code": "service_unavailable",
                "message": "Database is currently unavailable",
                "details": None,
            },
        }

    # 2. OperationalError during DB query -> 503 service_unavailable (no connection string leaked)
    class FailingConnSession:
        def execute(self, *_args, **_kwargs):
            raise OperationalError("SELECT 1", {}, Exception("postgresql://secret@host:5432/db down"))

    def _override_op_err():
        yield FailingConnSession()

    app.dependency_overrides[get_db] = _override_op_err
    res_op = client.get("/api/v1/categories")
    assert res_op.status_code == 503
    assert res_op.json()["error"]["code"] == "service_unavailable"
    assert "secret" not in res_op.text

    # 3. Unexpected ProgrammingError -> 500 internal_error (no SQL leaked)
    class FailingQuerySession:
        def execute(self, *_args, **_kwargs):
            raise ProgrammingError("SELECT bad_col", {}, Exception("column bad_col does not exist"))

    def _override_prog_err():
        yield FailingQuerySession()

    app.dependency_overrides[get_db] = _override_prog_err
    res_prog = client.get("/api/v1/categories")
    assert res_prog.status_code == 500
    assert res_prog.json() == {
        "success": False,
        "error": {
            "code": "internal_error",
            "message": "An unexpected error occurred",
            "details": None,
        },
    }
    assert "bad_col" not in res_prog.text
    app.dependency_overrides.clear()
    database.get_engine.cache_clear()
