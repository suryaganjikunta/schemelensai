"""Comprehensive tests for the full SchemeProof AI Admin Dashboard backend (R4 + R1/R2/R3 monitoring)."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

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


def _build_env(*, auth_limit: int = 50, protected_limit: int = 120, verify_limit: int = 50):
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
    with factory() as s:
        seed_database(s)
        create_initial_admin(
            s,
            username="dash_admin",
            email="dash_admin@schemeproof.test",
            password="AdminStrongPassword123!",
            full_name="Dashboard Admin",
        )

    app_settings = Settings(
        _env_file=None,
        auth_secret_key="dashboard-test-secret-key-at-least-32-characters!!",
        auth_login_rate_limit=auth_limit,
        api_protected_rate_limit=protected_limit,
        verify_rate_limit=verify_limit,
    )
    app = create_app(app_settings)

    def _override_db():
        with factory() as session:
            yield session

    app.dependency_overrides[get_db] = _override_db
    return engine, factory, TestClient(app)


def _register_citizen(client: TestClient, username: str, email: str) -> tuple[str, str]:
    reg = client.post(
        "/api/v1/auth/register",
        json={"username": username, "email": email, "password": "CitizenPassword99!", "full_name": username},
    )
    assert reg.status_code == 201
    uid = reg.json()["data"]["id"]
    login = client.post("/api/v1/auth/login", json={"identifier": username, "password": "CitizenPassword99!"})
    assert login.status_code == 200
    return uid, login.json()["data"]["access_token"]


def _login_admin(client: TestClient) -> tuple[str, str]:
    res = client.post(
        "/api/v1/auth/login",
        json={"identifier": "dash_admin", "password": "AdminStrongPassword123!"},
    )
    assert res.status_code == 200
    return res.json()["data"]["user"]["id"], res.json()["data"]["access_token"]


def test_all_new_admin_endpoints_enforce_401_and_403():
    engine, _, client = _build_env()
    try:
        _, cit_tok = _register_citizen(client, "cit_blocked", "cb@example.com")
        cit_hdr = {"Authorization": f"Bearer {cit_tok}"}

        endpoints = [
            ("GET", "/api/v1/admin/dashboard-stats", None),
            ("GET", "/api/v1/admin/schemes", None),
            ("GET", "/api/v1/admin/schemes/pm-kisan", None),
            ("PATCH", "/api/v1/admin/users/00000000-0000-0000-0000-000000000001/role", {"role": "ADMIN"}),
            ("GET", "/api/v1/admin/users/00000000-0000-0000-0000-000000000001/activity", None),
            ("GET", "/api/v1/admin/verifications", None),
            ("GET", "/api/v1/admin/eligibility-monitoring", None),
            ("GET", "/api/v1/admin/security-center", None),
        ]
        for method, path, body in endpoints:
            assert client.request(method, path, json=body).status_code == 401
            assert client.request(method, path, json=body, headers=cit_hdr).status_code == 403
    finally:
        client.app.dependency_overrides.clear()
        engine.dispose()


def test_dashboard_stats_verification_and_eligibility_telemetry_are_real_and_redacted():
    engine, _, client = _build_env()
    try:
        _, adm_tok = _login_admin(client)
        adm_hdr = {"Authorization": f"Bearer {adm_tok}"}

        # Trigger a real verification with PII that must be scrubbed in telemetry
        v_res = client.post(
            "/api/v1/verify",
            json={
                "message": (
                    "URGENT PM-KISAN update! Pay Rs 500 registration fee and send OTP 445566 "
                    "Aadhaar 1234 5678 9012 to https://fake-pmkisan-claim.xyz"
                ),
                "channel": "WHATSAPP",
                "language": "en",
            },
        )
        assert v_res.status_code == 200

        # Trigger a real eligibility check
        e_res = client.post(
            "/api/v1/schemes/pmjjby/eligibility",
            json={"fields": {"age": 30}, "language": "en"},
        )
        assert e_res.status_code == 200

        stats = client.get("/api/v1/admin/dashboard-stats", headers=adm_hdr)
        assert stats.status_code == 200
        cards = stats.json()["data"]["cards"]
        assert cards["total_schemes"] == 21
        assert cards["total_verifications"] == 1
        assert cards["suspicious_verifications"] == 1
        assert cards["total_eligibility_checks"] == 1
        assert stats.json()["data"]["system_status"]["database_up"] is True

        ver_mon = client.get("/api/v1/admin/verifications?search=pmkisan", headers=adm_hdr)
        assert ver_mon.status_code == 200
        ver_data = ver_mon.json()["data"]
        assert ver_data["classifier_info"]["v3_linear_deployed"] is False
        assert ver_data["classifier_info"]["ml_can_grant_genuine"] is False
        assert ver_data["summary"]["total_requests"] == 1
        assert "1234 5678 9012" not in ver_mon.text
        assert "445566" not in ver_mon.text

        elig_mon = client.get("/api/v1/admin/eligibility-monitoring?search=pmjjby", headers=adm_hdr)
        assert elig_mon.status_code == 200
        assert elig_mon.json()["data"]["summary"]["total_checks"] == 1
        assert elig_mon.json()["data"]["summary"]["missing_info_cases"] == 1
    finally:
        client.app.dependency_overrides.clear()
        engine.dispose()


def test_scheme_crud_user_role_management_audit_filters_and_security_center():
    engine, _, client = _build_env()
    try:
        cit_id, _ = _register_citizen(client, "citizen_role_test", "crt@example.com")
        adm_id, adm_tok = _login_admin(client)
        adm_hdr = {"Authorization": f"Bearer {adm_tok}"}

        # Admin scheme list & filters (includes archived after deactivation)
        all_schemes = client.get("/api/v1/admin/schemes?limit=50", headers=adm_hdr)
        assert all_schemes.status_code == 200
        assert all_schemes.json()["data"]["total"] == 21

        # Create scheme
        create_res = client.post(
            "/api/v1/admin/schemes",
            headers=adm_hdr,
            json={
                "slug": "test-admin-crud-scheme",
                "category_slug": "agriculture",
                "government_level": "CENTRAL",
                "department": {"en": "Ministry of Agriculture"},
                "name": {"en": "Test Admin CRUD Scheme"},
                "short_description": {"en": "Initial description."},
                "official_url": "https://example.gov.in/admin-crud",
                "verification_status": "UNVERIFIED",
                "sources": [
                    {
                        "source_key": "crud-src-1",
                        "title": "Official CRUD Source",
                        "url": "https://example.gov.in/admin-crud",
                        "authority": "Test Authority",
                        "document_type": "PORTAL",
                        "accessed_at": "2026-12-19",
                    }
                ],
            },
        )
        assert create_res.status_code == 201

        # Update scheme + attach second source
        upd_res = client.patch(
            "/api/v1/admin/schemes/test-admin-crud-scheme",
            headers=adm_hdr,
            json={
                "category_slug": "education-scholarships",
                "short_description": {"en": "Updated via admin dashboard."},
                "add_source": {
                    "source_key": "crud-src-2",
                    "title": "Official G.O. Addendum",
                    "url": "https://example.gov.in/admin-crud-go",
                    "authority": "Test Authority",
                    "document_type": "GUIDELINES",
                    "accessed_at": "2026-12-19",
                },
            },
        )
        assert upd_res.status_code == 200
        assert len(upd_res.json()["data"]["sources"]) == 2
        assert upd_res.json()["data"]["category"]["slug"] == "education-scholarships"

        # Archive scheme -> visible when is_active=false
        del_res = client.delete("/api/v1/admin/schemes/test-admin-crud-scheme", headers=adm_hdr)
        assert del_res.status_code == 200
        assert del_res.json()["data"]["is_active"] is False

        archived = client.get("/api/v1/admin/schemes?is_active=false", headers=adm_hdr)
        assert archived.status_code == 200
        assert any(s["slug"] == "test-admin-crud-scheme" for s in archived.json()["data"]["items"])

        # User search, role promote/revoke, self-demotion block, and activity inspection
        search_u = client.get("/api/v1/admin/users?search=citizen_role_test&role=CITIZEN", headers=adm_hdr)
        assert search_u.status_code == 200
        assert search_u.json()["data"]["total"] == 1
        assert "password_hash" not in search_u.text

        self_demote = client.patch(
            f"/api/v1/admin/users/{adm_id}/role",
            headers=adm_hdr,
            json={"role": "CITIZEN"},
        )
        assert self_demote.status_code == 400

        promote = client.patch(
            f"/api/v1/admin/users/{cit_id}/role",
            headers=adm_hdr,
            json={"role": "ADMIN"},
        )
        assert promote.status_code == 200
        assert promote.json()["data"]["role"] == "ADMIN"

        revoke = client.patch(
            f"/api/v1/admin/users/{cit_id}/role",
            headers=adm_hdr,
            json={"role": "CITIZEN"},
        )
        assert revoke.status_code == 200
        assert revoke.json()["data"]["role"] == "CITIZEN"

        act = client.get(f"/api/v1/admin/users/{cit_id}/activity", headers=adm_hdr)
        assert act.status_code == 200
        assert "password_hash" not in act.text

        # Security audit log filters
        filtered_logs = client.get(
            "/api/v1/admin/security-audit-logs?action=ADMIN_UPDATE_USER_ROLE&actor=dash_admin&limit=10",
            headers=adm_hdr,
        )
        assert filtered_logs.status_code == 200
        assert filtered_logs.json()["data"]["total"] == 2
        assert filtered_logs.json()["data"]["items"][0]["actor_username"] == "dash_admin"

        # Security Center zero-secret exposure check
        sec_center = client.get("/api/v1/admin/security-center", headers=adm_hdr)
        assert sec_center.status_code == 200
        assert "dashboard-test-secret-key" not in sec_center.text
        assert "AdminStrongPassword123!" not in sec_center.text
        assert sec_center.json()["data"]["infrastructure"]["postgresql_live_tested"] is False
    finally:
        client.app.dependency_overrides.clear()
        engine.dispose()


def test_interactive_create_admin_refuses_production():
    env = os.environ.copy()
    env["APP_ENV"] = "production"
    env["DATABASE_URL"] = "postgresql+psycopg://u:p@db:5432/schemeproof"
    env["AUTH_SECRET_KEY"] = "p" * 40
    env["CORS_ORIGINS"] = "https://schemeproof.example.gov.in"
    backend_dir = Path(__file__).resolve().parents[1]

    proc = subprocess.run(
        [sys.executable, "-m", "app.db.create_admin", "--interactive"],
        cwd=str(backend_dir),
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode != 0
    assert "APP_ENV=production" in (proc.stdout + proc.stderr)


def test_promote_user_to_admin_and_refuses_production():
    from sqlalchemy import select

    from app.db.create_admin import promote_user_to_admin
    from app.models import SecurityAuditLog, UserRole

    engine, factory, client = _build_env()
    try:
        _register_citizen(client, "promote_me", "promote@example.com")
        with factory() as session:
            promoted = promote_user_to_admin(session, "promote_me")
            assert promoted.role == UserRole.ADMIN
            assert promoted.is_active is True
            actions = [r.action for r in session.scalars(select(SecurityAuditLog)).all()]
            assert "CLI_PROMOTE_ADMIN" in actions
    finally:
        client.app.dependency_overrides.clear()
        engine.dispose()

    env = os.environ.copy()
    env["APP_ENV"] = "production"
    env["DATABASE_URL"] = "postgresql+psycopg://u:p@db:5432/schemeproof"
    env["AUTH_SECRET_KEY"] = "p" * 40
    env["CORS_ORIGINS"] = "https://schemeproof.example.gov.in"
    backend_dir = Path(__file__).resolve().parents[1]

    proc = subprocess.run(
        [sys.executable, "-m", "app.db.create_admin", "--promote", "promote_me"],
        cwd=str(backend_dir),
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode != 0
    assert "APP_ENV=production" in (proc.stdout + proc.stderr)
