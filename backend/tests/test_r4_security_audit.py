"""Dedicated R4 security, IDOR, auth auditing, log redaction, and admin CRUD test suite."""

from __future__ import annotations

import logging
import time

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings
from app.core.database import get_db
from app.db.create_admin import create_initial_admin
from app.db.seed import seed_database
from app.main import create_app
from app.models import Base, SecurityAuditLog, UserRole
from app.security import (
    SensitiveDataLogFilter,
    create_access_token,
    hash_password,
    sanitize_audit_metadata,
    verify_password,
)


def _build_env(*, auth_limit: int = 20, protected_limit: int = 100, verify_limit: int = 5):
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
            username="r4_admin",
            email="r4_admin@schemeproof.test",
            password="AdminStrongPassword123!",
            full_name="Security Admin",
        )

    app_settings = Settings(
        _env_file=None,
        auth_secret_key="r4-audit-secret-key-at-least-32-characters-long!",
        auth_login_rate_limit=auth_limit,
        api_protected_rate_limit=protected_limit,
        verify_rate_limit=verify_limit,
        max_request_body_bytes=4096,
    )
    app = create_app(app_settings)

    def _override_db():
        with factory() as session:
            yield session

    app.dependency_overrides[get_db] = _override_db
    return engine, factory, app_settings, TestClient(app)


def _register_and_login(client: TestClient, username: str, email: str, password: str = "CitizenPass99!") -> str:
    reg = client.post(
        "/api/v1/auth/register",
        json={"username": username, "email": email, "password": password, "full_name": username},
    )
    assert reg.status_code == 201
    login = client.post("/api/v1/auth/login", json={"identifier": username, "password": password})
    assert login.status_code == 200
    return login.json()["data"]["access_token"]


def _login_admin(client: TestClient) -> str:
    res = client.post(
        "/api/v1/auth/login",
        json={"identifier": "r4_admin", "password": "AdminStrongPassword123!"},
    )
    assert res.status_code == 200
    return res.json()["data"]["access_token"]


def test_security_headers_and_malformed_json_error_handling():
    engine, _, _, client = _build_env()
    try:
        res = client.get("/api/v1/schemes")
        assert res.status_code == 200
        assert res.headers["x-content-type-options"] == "nosniff"
        assert res.headers["x-frame-options"] == "DENY"
        assert res.headers["referrer-policy"] == "no-referrer"
        assert "permissions-policy" in {k.lower() for k in res.headers}
        assert res.headers["x-permitted-cross-domain-policies"] == "none"

        bad_json = client.post(
            "/api/v1/auth/login",
            content=b"{not-valid-json",
            headers={"Content-Type": "application/json"},
        )
        assert bad_json.status_code == 422
        assert "Traceback" not in bad_json.text
    finally:
        client.app.dependency_overrides.clear()
        engine.dispose()


def test_citizen_idor_blocked_and_audited_plus_data_deletion():
    engine, factory, _, client = _build_env()
    try:
        tok_a = _register_and_login(client, "citizen_a", "a@example.com")
        tok_b = _register_and_login(client, "citizen_b", "b@example.com")
        hdr_a = {"Authorization": f"Bearer {tok_a}"}
        hdr_b = {"Authorization": f"Bearer {tok_b}"}

        # Unauthenticated citizen route -> 401
        assert client.get("/api/v1/citizen/bookmarks").status_code == 401
        assert client.get("/api/v1/citizen/eligibility-history").status_code == 401

        # Citizen A saves a bookmark and a sanitized eligibility record
        bm = client.post("/api/v1/citizen/bookmarks", json={"scheme_slug": "pm-kisan"}, headers=hdr_a)
        assert bm.status_code == 201

        rec = client.post(
            "/api/v1/citizen/eligibility-history",
            json={
                "scheme_slug": "pm-kisan",
                "outcome": "ELIGIBLE",
                "is_definitive": True,
                "summary": "Satisfied verified rules; Aadhaar 1234 5678 9012 redacted",
                "verified_rules_count": 10,
                "unverified_rules_count": 0,
                "missing_fields": [],
            },
            headers=hdr_a,
        )
        assert rec.status_code == 201
        record_id = rec.json()["data"]["id"]
        assert "1234 5678 9012" not in rec.json()["data"]["summary"]

        # Citizen B cannot see A's bookmarks, read A's record (403 IDOR), or delete A's record (403 IDOR)
        assert client.get("/api/v1/citizen/bookmarks", headers=hdr_b).json()["data"]["total"] == 0
        idor_read = client.get(f"/api/v1/citizen/eligibility-history/{record_id}", headers=hdr_b)
        assert idor_read.status_code == 403
        idor_del = client.delete(f"/api/v1/citizen/eligibility-history/{record_id}", headers=hdr_b)
        assert idor_del.status_code == 403

        # Citizen self-profile update rejects role escalation
        esc = client.patch("/api/v1/auth/me", json={"full_name": "Evil", "role": "ADMIN"}, headers=hdr_a)
        assert esc.status_code == 422
        upd = client.patch("/api/v1/auth/me", json={"full_name": "Citizen A Updated"}, headers=hdr_a)
        assert upd.status_code == 200
        assert upd.json()["data"]["full_name"] == "Citizen A Updated"

        # Citizen A can delete all their own data cleanly
        erase = client.delete("/api/v1/citizen/data", headers=hdr_a)
        assert erase.status_code == 200
        assert erase.json()["data"]["deleted_bookmarks"] == 1
        assert erase.json()["data"]["deleted_eligibility_records"] == 1

        with factory() as session:
            actions = [r.action for r in session.scalars(select(SecurityAuditLog)).all()]
            assert "AUTHZ_IDOR_DENIED" in actions
            assert "AUTH_PROFILE_UPDATED" in actions
            assert "CITIZEN_DELETE_DATA" in actions
    finally:
        client.app.dependency_overrides.clear()
        engine.dispose()


def test_admin_scheme_crud_unauthorized_blocking_and_security_audit_logs():
    engine, factory, _, client = _build_env()
    try:
        citizen_tok = _register_and_login(client, "cit_noadmin", "cna@example.com")
        admin_tok = _login_admin(client)
        cit_hdr = {"Authorization": f"Bearer {citizen_tok}"}
        adm_hdr = {"Authorization": f"Bearer {admin_tok}"}

        new_scheme_payload = {
            "slug": "test-r4-welfare-scheme",
            "category_slug": "agriculture",
            "government_level": "CENTRAL",
            "department": {"en": "Ministry of Agriculture Test"},
            "name": {"en": "Test R4 Welfare Scheme"},
            "short_description": {"en": "Created by admin governance endpoint during automated test."},
            "official_url": "https://example.gov.in/test-r4",
            "verification_status": "UNVERIFIED",
            "sources": [
                {
                    "source_key": "test-r4-src",
                    "title": "Test R4 Official Portal",
                    "url": "https://example.gov.in/test-r4",
                    "authority": "Test Authority",
                    "document_type": "PORTAL",
                    "accessed_at": "2026-12-19",
                }
            ],
        }

        # Unauthorized & citizen attempts blocked and audited
        assert client.post("/api/v1/admin/schemes", json=new_scheme_payload).status_code == 401
        assert (
            client.post("/api/v1/admin/schemes", json=new_scheme_payload, headers=cit_hdr).status_code
            == 403
        )
        assert client.get("/api/v1/admin/security-audit-logs", headers=cit_hdr).status_code == 403

        # SSRF private-IP URL rejected
        ssrf_payload = {**new_scheme_payload, "official_url": "http://169.254.169.254/latest/meta-data/"}
        assert client.post("/api/v1/admin/schemes", json=ssrf_payload, headers=adm_hdr).status_code == 422

        # Failed login recorded in security audit logs without leaking password
        bad_login = client.post(
            "/api/v1/auth/login",
            json={"identifier": "cit_noadmin", "password": "SuperSecretWrongPassword99!"},
        )
        assert bad_login.status_code == 401

        # Admin create, update, deactivate scheme cleanly
        created = client.post("/api/v1/admin/schemes", json=new_scheme_payload, headers=adm_hdr)
        assert created.status_code == 201
        assert created.json()["data"]["slug"] == "test-r4-welfare-scheme"

        updated = client.patch(
            "/api/v1/admin/schemes/test-r4-welfare-scheme",
            json={"short_description": {"en": "Updated scheme description."}, "review_note": "Verified"},
            headers=adm_hdr,
        )
        assert updated.status_code == 200
        assert updated.json()["data"]["short_description"]["en"] == "Updated scheme description."

        deactivated = client.delete("/api/v1/admin/schemes/test-r4-welfare-scheme", headers=adm_hdr)
        assert deactivated.status_code == 200
        assert deactivated.json()["data"]["is_active"] is False

        # SQLi-like slug handled safely via parameterized query
        assert client.get("/api/v1/schemes/' OR '1'='1").status_code == 404

        logs_res = client.get("/api/v1/admin/security-audit-logs?limit=100", headers=adm_hdr)
        assert logs_res.status_code == 200
        assert "SuperSecretWrongPassword99!" not in logs_res.text
        assert admin_tok not in logs_res.text
        actions = {item["action"] for item in logs_res.json()["data"]["items"]}
        assert {
            "AUTH_REGISTER",
            "AUTH_LOGIN_SUCCESS",
            "AUTH_LOGIN_FAILURE",
            "AUTHZ_FORBIDDEN",
            "ADMIN_CREATE_SCHEME",
            "ADMIN_UPDATE_SCHEME",
            "ADMIN_DEACTIVATE_SCHEME",
        }.issubset(actions)

        with factory() as session:
            assert len(session.scalars(select(SecurityAuditLog)).all()) >= 7
    finally:
        client.app.dependency_overrides.clear()
        engine.dispose()


def test_expired_token_eligibility_rate_limit_and_log_redaction(monkeypatch):
    engine, _, app_settings, client = _build_env(verify_limit=5)
    try:
        # Expired JWT rejected with 401
        import uuid

        base_now = int(time.time()) - 7200
        monkeypatch.setattr("app.security.tokens.time.time", lambda: base_now)
        expired_tok, _ = create_access_token(
            user_id=uuid.uuid4(),
            username="expired_user",
            role=UserRole.CITIZEN,
            app_settings=app_settings,
        )
        monkeypatch.undo()
        assert (
            client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {expired_tok}"}).status_code
            == 401
        )

        # Eligibility endpoint rate limiting returns 429
        for _ in range(5):
            r = client.post("/api/v1/schemes/pmjjby/eligibility", json={"fields": {"age": 30}})
            assert r.status_code == 200
        blocked = client.post("/api/v1/schemes/pmjjby/eligibility", json={"fields": {"age": 30}})
        assert blocked.status_code == 429

        # Oversized payload rejected with 413
        big = client.post("/api/v1/schemes/pmjjby/eligibility", json={"fields": {"note": "x" * 5000}})
        assert big.status_code == 413

        # Password hashing invariant
        h = hash_password("SecureTestPass123!")
        assert h.startswith("scrypt$16384$8$1$")
        assert verify_password("SecureTestPass123!", h) is True

        # Sensitive log filter & audit metadata sanitization
        flt = SensitiveDataLogFilter()
        rec = logging.LogRecord(
            name="app.test",
            level=logging.INFO,
            pathname=__file__,
            lineno=1,
            msg="Header Bearer eyJhbGciOiJIUzI1NiJ9.payload.sig password=MySecretPassword123 Aadhaar 1234 5678 9012",
            args=(),
            exc_info=None,
        )
        flt.filter(rec)
        assert "eyJhbGciOiJIUzI1NiJ9" not in rec.getMessage()
        assert "MySecretPassword123" not in rec.getMessage()
        assert "1234 5678 9012" not in rec.getMessage()

        sanitized = sanitize_audit_metadata(
            {"password": "secret", "otp_code": "123456", "safe": "ok", "note": "mobile 9876543210"}
        )
        assert sanitized["password"] == "[redacted]"
        assert sanitized["otp_code"] == "[redacted]"
        assert sanitized["safe"] == "ok"
        assert "9876543210" not in sanitized["note"]
    finally:
        client.app.dependency_overrides.clear()
        engine.dispose()
