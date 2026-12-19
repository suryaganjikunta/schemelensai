"""Comprehensive tests for source registry, recommendations, Hindi AI, fraud alerts, SSRF & monitoring."""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings, is_safe_external_url
from app.core.database import get_db
from app.db.seed import seed_database
from app.main import create_app
from app.models import Base, User, UserRole
from app.security import create_access_token, hash_password
from app.services.source_registry_service import compute_source_freshness


@pytest.fixture
def adv_env():
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def _fk(dbapi_conn, _rec):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    with factory() as session:
        seed_database(session)
        admin = User(
            username="adv_admin",
            email="adv_admin@example.gov.in",
            password_hash=hash_password("AdminPass123!"),
            role=UserRole.ADMIN,
            is_active=True,
        )
        citizen = User(
            username="adv_citizen",
            email="adv_citizen@example.com",
            password_hash=hash_password("CitizenPass123!"),
            role=UserRole.CITIZEN,
            is_active=True,
        )
        session.add_all([admin, citizen])
        session.commit()
        admin_id = str(admin.id)
        citizen_id = str(citizen.id)

    cfg = Settings(_env_file=None, auth_secret_key="test-secret-key-at-least-32-chars-long-adv")
    app = create_app(cfg)

    def _override_db():
        with factory() as session:
            yield session

    app.dependency_overrides[get_db] = _override_db
    admin_tok, _ = create_access_token(user_id=admin_id, username="adv_admin", role=UserRole.ADMIN, app_settings=cfg)
    citizen_tok, _ = create_access_token(user_id=citizen_id, username="adv_citizen", role=UserRole.CITIZEN, app_settings=cfg)
    try:
        yield (
            TestClient(app),
            {"Authorization": f"Bearer {admin_tok}"},
            {"Authorization": f"Bearer {citizen_tok}"},
        )
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def test_source_registry_freshness_and_fingerprints(adv_env):
    client, _, _ = adv_env
    today = date.today()
    assert compute_source_freshness(today - timedelta(days=10), today=today)[1] == "FRESH"
    assert compute_source_freshness(today - timedelta(days=120), today=today)[1] == "AGING"
    assert compute_source_freshness(today - timedelta(days=200), today=today)[1] == "STALE"

    res = client.get("/api/v1/sources/registry")
    assert res.status_code == 200
    assert res.headers["cache-control"] == "no-store"
    data = res.json()["data"]
    assert data["summary"]["total_schemes"] == 21
    assert data["summary"]["total_sources"] >= 40
    fingerprints = [s["change_fingerprint"] for s in data["schemes"]]
    assert all(len(fp) == 16 for fp in fingerprints)
    # Deterministic fingerprint across repeated calls
    res2 = client.get("/api/v1/sources/registry")
    assert [s["change_fingerprint"] for s in res2.json()["data"]["schemes"]] == fingerprints


def test_personalized_scheme_recommendations_and_privacy_bounds(adv_env):
    client, _, _ = adv_env
    farmer_res = client.post(
        "/api/v1/schemes/recommend",
        json={"age": 38, "state_code": "AP", "occupation": "farmer", "language": "en"},
    )
    assert farmer_res.status_code == 200
    assert farmer_res.headers["cache-control"] == "no-store"
    farmer_data = farmer_res.json()["data"]
    assert farmer_data["total_evaluated"] == 21
    slugs = [r["slug"] for r in farmer_data["recommendations"]]
    assert "pm-kisan" in slugs
    assert "ap-annadata-sukhibhava" in slugs

    # Out-of-state user should not get AP-only state schemes
    mh_res = client.post(
        "/api/v1/schemes/recommend",
        json={"age": 30, "state_code": "MH", "occupation": "farmer"},
    )
    assert mh_res.status_code == 200
    mh_slugs = [r["slug"] for r in mh_res.json()["data"]["recommendations"]]
    assert "ap-annadata-sukhibhava" not in mh_slugs
    assert "pm-kisan" in mh_slugs

    # Extra sensitive field rejected (422)
    bad_res = client.post(
        "/api/v1/schemes/recommend",
        json={"age": 30, "aadhaar_number": "123456789012"},
    )
    assert bad_res.status_code == 422


def test_ai_assistant_native_hindi_grounded_redirect_and_refusal(adv_env):
    client, _, _ = adv_env
    status_res = client.get("/api/v1/assistant/status")
    assert status_res.status_code == 200
    assert "hi" in status_res.json()["data"]["supported_languages"]

    ask_res = client.post(
        "/api/v1/assistant/ask",
        json={"question": "PM-KISAN के लाभ क्या हैं?", "language": "hi"},
    )
    assert ask_res.status_code == 200
    ask_data = ask_res.json()["data"]
    assert ask_data["language"] == "hi"
    assert ask_data["mode"] == "GROUNDED_FALLBACK"
    assert "last verified" in ask_data["answer"]
    assert ask_data["fallback_notice"] is not None

    redir_res = client.post(
        "/api/v1/assistant/ask",
        json={"question": "क्या मैं PM-KISAN के लिए पात्र हूँ?", "language": "hi"},
    )
    assert redir_res.status_code == 200
    assert redir_res.json()["data"]["redirect_to_eligibility_checker"] is True

    refuse_res = client.post(
        "/api/v1/assistant/ask",
        json={"question": "Ayushman Bharat की आय सीमा क्या है?", "language": "hi"},
    )
    assert refuse_res.status_code == 200
    assert refuse_res.json()["data"]["matched_schemes"] == []

    explain_res = client.post(
        "/api/v1/schemes/pm-kisan/explain",
        json={"language": "hi", "focus": "benefits"},
    )
    assert explain_res.status_code == 200
    assert explain_res.json()["data"]["language"] == "hi"


def test_fraud_alert_report_pii_redaction_moderation_monitoring_and_export(adv_env):
    client, admin_hdr, citizen_hdr = adv_env
    rep_res = client.post(
        "/api/v1/fraud-alerts/report",
        json={
            "message": "URGENT PM-KISAN bonus! Pay ₹199 UPI fee, share OTP 778899 & phone 9876543210 at http://pmkisan-scam.xyz/pay",
            "channel": "WHATSAPP",
            "language": "en",
        },
    )
    assert rep_res.status_code == 200
    rep_data = rep_res.json()["data"]["report"]
    report_id = rep_data["id"]
    assert rep_data["moderation_status"] == "PENDING_REVIEW"
    assert "778899" not in rep_data["redacted_excerpt"]
    assert "9876543210" not in rep_data["redacted_excerpt"]
    assert "pmkisan-scam.xyz" in rep_data["extracted_domains"]

    # Before admin review: pending == 1, confirmed == 0
    trends_before = client.get("/api/v1/fraud-alerts/trends").json()["data"]
    assert trends_before["pending_review_count"] == 1
    assert trends_before["confirmed_scam_count"] == 0
    assert trends_before["confirmed_alerts"] == []

    # Citizen cannot moderate or access monitoring/export (403)
    assert client.get("/api/v1/admin/fraud-reports", headers=citizen_hdr).status_code == 403
    assert client.get("/api/v1/admin/monitoring", headers=citizen_hdr).status_code == 403
    assert client.get("/api/v1/admin/export/report", headers=citizen_hdr).status_code == 403

    # Admin confirms scam report with PII in note (redacted cleanly)
    mod_res = client.patch(
        f"/api/v1/admin/fraud-reports/{report_id}",
        headers=admin_hdr,
        json={"moderation_status": "CONFIRMED_SCAM", "moderator_note": "Verified scam; redact 9988776655"},
    )
    assert mod_res.status_code == 200
    assert "9988776655" not in (mod_res.json()["data"]["moderator_note"] or "")

    trends_after = client.get("/api/v1/fraud-alerts/trends").json()["data"]
    assert trends_after["confirmed_scam_count"] == 1
    assert len(trends_after["confirmed_alerts"]) == 1

    # Admin monitoring snapshot reflects real DB counts
    mon_res = client.get("/api/v1/admin/monitoring", headers=admin_hdr)
    assert mon_res.status_code == 200
    mon = mon_res.json()["data"]
    assert mon["fraud_reports_summary"]["confirmed_scam_count"] == 1
    assert mon["source_registry_summary"]["total_schemes"] == 21

    # Admin export downloads JSON attachment and creates audit log
    exp_res = client.get("/api/v1/admin/export/report", headers=admin_hdr)
    assert exp_res.status_code == 200
    assert "attachment" in exp_res.headers.get("content-disposition", "")
    assert exp_res.headers["cache-control"] == "no-store"
    exp_json = exp_res.json()
    assert exp_json["fraud_trends"]["confirmed_scam_count"] == 1

    logs_res = client.get("/api/v1/admin/audit-logs", headers=admin_hdr)
    actions = {item["action"] for item in logs_res.json()["data"]["items"]}
    assert "ADMIN_MODERATE_FRAUD_REPORT" in actions
    assert "ADMIN_EXPORT_REPORT" in actions


def test_ssrf_url_guard_and_sqli_xss_safety(adv_env):
    assert is_safe_external_url("https://api.telegram.org", allow_private_hosts=False) is True
    assert is_safe_external_url("http://169.254.169.254/latest/meta-data", allow_private_hosts=False) is False
    assert is_safe_external_url("http://127.0.0.1:8000", allow_private_hosts=False) is False
    assert is_safe_external_url("http://10.0.0.5:11434", allow_private_hosts=False) is False
    assert is_safe_external_url("http://localhost:11434", allow_private_hosts=False) is False
    assert is_safe_external_url("http://metadata.internal", allow_private_hosts=False) is False
    assert is_safe_external_url("http://localhost:11434", allow_private_hosts=True) is True

    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            app_env="production",
            auth_secret_key="x" * 40,
            ai_base_url="http://169.254.169.254/latest/meta-data",
        )
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            app_env="production",
            auth_secret_key="x" * 40,
            telegram_api_base_url="http://127.0.0.1:9999",
        )

    client, _, _ = adv_env
    sqli_res = client.get("/api/v1/schemes", params={"search": "' OR 1=1; --"})
    assert sqli_res.status_code == 200
    assert sqli_res.json()["data"]["total"] == 0

    xss_res = client.post(
        "/api/v1/verify",
        json={"message": "<script>alert(1)</script> PM-KISAN update check?", "channel": "WHATSAPP", "language": "en"},
    )
    assert xss_res.status_code == 200
    assert xss_res.headers["x-content-type-options"] == "nosniff"
    assert xss_res.headers["x-frame-options"] == "DENY"
