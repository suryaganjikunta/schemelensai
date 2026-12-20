"""End-to-end NFR integration test covering multilingual verification, eligibility, RBAC, and telemetry."""

from __future__ import annotations

import time

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings
from app.core.database import get_db
from app.db.create_admin import create_initial_admin
from app.db.seed import seed_database
from app.main import create_app
from app.models import Base


def _build_test_app() -> TestClient:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def _enable_fks(dbapi_conn, _record):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    with factory() as session:
        seed_database(session)
        create_initial_admin(
            session,
            username="nfr_admin",
            email="nfr_admin@example.gov.in",
            password="AdminStrongPassword#2026",
            full_name="NFR Admin",
        )

    app_settings = Settings(
        _env_file=None,
        app_env="development",
        ai_provider="fallback",
        ocr_prewarm_on_startup=False,
        telegram_mode="disabled",
        auth_secret_key="nfr-test-secret-key-at-least-32-characters!!",
        auth_login_rate_limit=50,
        api_protected_rate_limit=200,
        verify_rate_limit=200,
    )
    app = create_app(app_settings)

    def _override_db():
        with factory() as session:
            yield session

    app.dependency_overrides[get_db] = _override_db
    return TestClient(app)


def test_nfr_e2e_multilingual_verify_eligibility_and_rbac_flow() -> None:
    with _build_test_app() as client:
        # 1. Select language (EN / TE / HI) -> verify suspicious message -> under 5s
        verify_cases = [
            (
                "en",
                "PM-KISAN gives Rs 15,000 today! Pay Rs 250 fee at http://pmkisan-free.xyz and share OTP.",
            ),
            (
                "te",
                "పీఎం కిసాన్ రూ. 15,000! వెంటనే రూ. 250 ఫీజు చెల్లించి http://pmkisan-free.xyz లో OTP చెప్పండి.",
            ),
            (
                "hi",
                "पीएम किसान ₹15,000 तुरंत! अभी ₹250 शुल्क भरें और http://pmkisan-free.xyz पर OTP साझा करें।",
            ),
        ]
        for lang, msg in verify_cases:
            t0 = time.perf_counter()
            v_resp = client.post(
                "/api/v1/verify",
                json={"message": msg, "channel": "WHATSAPP", "language": lang},
            )
            elapsed_s = time.perf_counter() - t0
            assert v_resp.status_code == 200, v_resp.text
            assert elapsed_s < 5.0, f"{lang} verify took {elapsed_s:.2f}s (> 5s)"
            v_data = v_resp.json()["data"]
            assert v_data["verdict"] == "LIKELY_FAKE"
            assert v_data["language"] == lang
            assert v_data["risk_score"] > 0
            assert len(v_data["suspicious_urls"]) >= 1

        # 2. Deterministic eligibility check -> under 5s
        t0 = time.perf_counter()
        e_resp = client.post(
            "/api/v1/schemes/pm-kisan/eligibility",
            json={
                "language": "te",
                "fields": {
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
                },
            },
        )
        assert (time.perf_counter() - t0) < 5.0
        assert e_resp.status_code == 200, e_resp.text
        e_data = e_resp.json()["data"]
        assert e_data["outcome"] == "ELIGIBLE"
        assert e_data["is_definitive"] is True

        # 3. Citizen registration, login, bookmark & sanitized history save
        reg_resp = client.post(
            "/api/v1/auth/register",
            json={
                "username": "nfr_citizen",
                "email": "nfr_citizen@example.com",
                "password": "CitizenStrongPassword#2026",
                "full_name": "NFR Citizen",
            },
        )
        assert reg_resp.status_code == 201, reg_resp.text
        c_login = client.post(
            "/api/v1/auth/login",
            json={"identifier": "nfr_citizen", "password": "CitizenStrongPassword#2026"},
        )
        assert c_login.status_code == 200, c_login.text
        c_token = c_login.json()["data"]["access_token"]
        c_headers = {"Authorization": f"Bearer {c_token}"}

        bm_resp = client.post(
            "/api/v1/citizen/bookmarks",
            json={"scheme_slug": "pm-kisan"},
            headers=c_headers,
        )
        assert bm_resp.status_code in (200, 201), bm_resp.text

        hist_resp = client.post(
            "/api/v1/citizen/eligibility-history",
            json={
                "scheme_slug": "pm-kisan",
                "outcome": e_data["outcome"],
                "is_definitive": e_data["is_definitive"],
                "summary": e_data["summary"][:200],
                "verified_rules_count": e_data["verified_rules_count"],
                "unverified_rules_count": e_data["unverified_rules_count"],
                "missing_fields": [],
            },
            headers=c_headers,
        )
        assert hist_resp.status_code == 201, hist_resp.text

        # 4. RBAC: Citizen strictly denied access to Admin API
        assert client.get("/api/v1/admin/overview", headers=c_headers).status_code == 403

        # 5. Admin login -> confirm monitoring telemetry recorded -> logout revokes token
        a_login = client.post(
            "/api/v1/auth/login",
            json={"identifier": "nfr_admin", "password": "AdminStrongPassword#2026"},
        )
        assert a_login.status_code == 200, a_login.text
        a_token = a_login.json()["data"]["access_token"]
        a_headers = {"Authorization": f"Bearer {a_token}"}

        ver_mon = client.get("/api/v1/admin/verifications", headers=a_headers)
        assert ver_mon.status_code == 200, ver_mon.text
        assert ver_mon.json()["data"]["total"] >= 3

        elig_mon = client.get("/api/v1/admin/eligibility-monitoring", headers=a_headers)
        assert elig_mon.status_code == 200, elig_mon.text
        assert elig_mon.json()["data"]["total"] >= 1

        assert client.post("/api/v1/auth/logout", headers=a_headers).status_code == 200
        assert client.get("/api/v1/admin/overview", headers=a_headers).status_code == 401
