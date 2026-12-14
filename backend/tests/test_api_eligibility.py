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


def _pm_kisan_valid_fields() -> dict:
    return {
        "landholding_farmer_family": True,
        "aadhaar_ekyc_completed": True,
        "aadhaar_seeded_bank_account": True,
        "is_institutional_landholder": False,
        "holds_constitutional_or_elected_post": False,
        "is_government_or_psu_employee": False,
        "monthly_pension_inr": 0,
        "paid_income_tax_last_ay": False,
        "is_registered_practicing_professional": False,
        "is_nri": False,
    }


def test_pm_kisan_eligible_assessment(seeded_client: TestClient):
    res = seeded_client.post(
        "/api/v1/schemes/pm-kisan/eligibility",
        json={"fields": _pm_kisan_valid_fields()},
    )
    assert res.status_code == 200
    assert res.headers["cache-control"] == "no-store"

    body = res.json()
    assert body["success"] is True
    data = body["data"]
    assert data["outcome"] == "ELIGIBLE"
    assert data["is_definitive"] is True
    assert data["verified_rules_count"] == 10
    assert data["unverified_rules_count"] == 0
    assert data["missing_fields"] == []
    assert data["conflicts"] == []
    assert len(data["sources"]) == 3
    assert "does not constitute official government approval" in data["disclaimer"]
    assert all("applicant_value" not in rule for rule in data["rule_results"])


def test_pm_kisan_ineligible_assessment(seeded_client: TestClient):
    fields = _pm_kisan_valid_fields()
    fields["aadhaar_seeded_bank_account"] = False
    fields["paid_income_tax_last_ay"] = True

    res = seeded_client.post(
        "/api/v1/schemes/pm-kisan/eligibility",
        json={"fields": fields},
    )
    assert res.status_code == 200
    data = res.json()["data"]
    assert data["outcome"] == "NOT_ELIGIBLE"
    assert data["is_definitive"] is True
    failed_keys = {r["rule_key"] for r in data["rule_results"] if r["status"] == "FAILED"}
    assert failed_keys == {"aadhaar-seeded-bank-account", "exclude-income-tax-payers"}


def test_pm_kisan_missing_information(seeded_client: TestClient):
    fields = _pm_kisan_valid_fields()
    del fields["aadhaar_seeded_bank_account"]
    del fields["monthly_pension_inr"]

    res = seeded_client.post(
        "/api/v1/schemes/pm-kisan/eligibility",
        json={"fields": fields},
    )
    assert res.status_code == 200
    data = res.json()["data"]
    assert data["outcome"] == "INSUFFICIENT_INFORMATION"
    assert data["is_definitive"] is False
    assert set(data["missing_fields"]) == {"aadhaar_seeded_bank_account", "monthly_pension_inr"}


def test_self_declared_vs_verified_exemptions(seeded_client: TestClient):
    fields = _pm_kisan_valid_fields()
    fields["monthly_pension_inr"] = 12000

    res_declared = seeded_client.post(
        "/api/v1/schemes/pm-kisan/eligibility",
        json={"fields": fields, "exemptions": ["MTS"]},
    )
    assert res_declared.status_code == 200
    assert res_declared.json()["data"]["outcome"] == "MANUAL_REVIEW"
    assert res_declared.json()["data"]["is_definitive"] is False

    res_verified = seeded_client.post(
        "/api/v1/schemes/pm-kisan/eligibility",
        json={"fields": fields, "verified_exemptions": ["MTS"]},
    )
    assert res_verified.status_code == 200
    assert res_verified.json()["data"]["outcome"] == "ELIGIBLE"
    assert res_verified.json()["data"]["is_definitive"] is True


def test_ap_scholarship_verification_restrictions_over_http(seeded_client: TestClient):
    res_pot = seeded_client.post(
        "/api/v1/schemes/ap-post-matric-scholarship-rtf-mtf/eligibility",
        json={
            "fields": {
                "domicile_state": "AP",
                "annual_family_income_inr": 150000,
                "attendance_percentage": 85,
            }
        },
    )
    assert res_pot.status_code == 200
    data = res_pot.json()["data"]
    assert data["scheme_verification_status"] == "PARTIALLY_VERIFIED"
    assert data["outcome"] == "POTENTIALLY_ELIGIBLE"
    assert data["is_definitive"] is False
    assert data["verified_rules_count"] == 1
    assert data["unverified_rules_count"] == 8
    unverified = [r for r in data["rule_results"] if r["review_status"] == "NEEDS_REVIEW"]
    assert len(unverified) == 8
    assert all(r["status"] == "UNVERIFIED_RULE" for r in unverified)

    # Verified domicile exclusion still gives definitive NOT_ELIGIBLE
    res_fail = seeded_client.post(
        "/api/v1/schemes/ap-post-matric-scholarship-rtf-mtf/eligibility",
        json={"fields": {"domicile_state": "MH"}},
    )
    assert res_fail.status_code == 200
    assert res_fail.json()["data"]["outcome"] == "NOT_ELIGIBLE"
    assert res_fail.json()["data"]["is_definitive"] is True


def test_conflicts_and_sensitive_data_redaction(seeded_client: TestClient):
    fields = _pm_kisan_valid_fields()
    fields["is_pensioner"] = False
    fields["monthly_pension_inr"] = 54321

    res = seeded_client.post(
        "/api/v1/schemes/pm-kisan/eligibility",
        json={
            "fields": fields,
            "document_fields": {"monthly_pension_inr": 65432},
        },
    )
    assert res.status_code == 200
    body_text = res.text
    assert "54321" not in body_text
    assert "65432" not in body_text

    data = res.json()["data"]
    assert data["outcome"] == "MANUAL_REVIEW"
    assert data["is_definitive"] is False
    assert len(data["conflicts"]) == 2
    for conflict in data["conflicts"]:
        for key, val in conflict["values"].items():
            if key != "is_pensioner":
                assert val == "[redacted]"


def test_invalid_applicant_payloads_return_422_without_echoing_input(seeded_client: TestClient):
    # 1. Domain validation error (negative pension)
    res_neg = seeded_client.post(
        "/api/v1/schemes/pm-kisan/eligibility",
        json={"fields": {"monthly_pension_inr": -9999}},
    )
    assert res_neg.status_code == 422
    assert res_neg.json()["success"] is False
    assert res_neg.json()["error"]["code"] == "validation_error"
    assert "-9999" not in res_neg.text

    # 2. Extra forbidden top-level field
    res_extra = seeded_client.post(
        "/api/v1/schemes/pm-kisan/eligibility",
        json={"fields": {}, "unexpected_secret": "do-not-echo"},
    )
    assert res_extra.status_code == 422
    assert res_extra.json()["error"]["code"] == "validation_error"
    assert "do-not-echo" not in res_extra.text


def test_unknown_scheme_eligibility_returns_404(seeded_client: TestClient):
    res = seeded_client.post(
        "/api/v1/schemes/unknown-scheme/eligibility",
        json={"fields": {}},
    )
    assert res.status_code == 404
    assert res.json()["error"]["code"] == "not_found"


def test_eligibility_database_failures_return_503_and_500(monkeypatch):
    monkeypatch.setattr(database.settings, "database_url", None)
    database.get_engine.cache_clear()
    app = create_app(Settings(_env_file=None))
    client = TestClient(app, raise_server_exceptions=False)

    res_unconf = client.post("/api/v1/schemes/pm-kisan/eligibility", json={"fields": {}})
    assert res_unconf.status_code == 503
    assert res_unconf.json()["error"]["code"] == "service_unavailable"

    class FailingConnSession:
        def scalar(self, *_args, **_kwargs):
            raise OperationalError("SELECT", {}, Exception("connection refused"))

    app.dependency_overrides[get_db] = lambda: FailingConnSession()
    res_op = client.post("/api/v1/schemes/pm-kisan/eligibility", json={"fields": {}})
    assert res_op.status_code == 503
    assert res_op.json()["error"]["code"] == "service_unavailable"

    class FailingQuerySession:
        def scalar(self, *_args, **_kwargs):
            raise ProgrammingError("SELECT", {}, Exception("syntax error near x"))

    app.dependency_overrides[get_db] = lambda: FailingQuerySession()
    res_prog = client.post("/api/v1/schemes/pm-kisan/eligibility", json={"fields": {}})
    assert res_prog.status_code == 500
    assert res_prog.json()["error"]["code"] == "internal_error"
    assert "syntax error" not in res_prog.text

    app.dependency_overrides.clear()
    database.get_engine.cache_clear()
