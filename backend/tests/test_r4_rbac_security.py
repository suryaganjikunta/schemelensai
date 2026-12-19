"""Comprehensive automated tests for R4 Authentication, RBAC, Rate Limiting, and Audit Logs."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings
from app.core.database import get_db
from app.db.create_admin import create_initial_admin
from app.db.seed import seed_database
from app.main import create_app
from app.models import AdminAuditLog, Base, User, UserRole
from app.security import create_access_token, hash_password, verify_password


def _build_r4_test_env(
    *,
    auth_login_rate_limit: int = 5,
    api_protected_rate_limit: int = 60,
    verify_rate_limit: int = 120,
    max_request_body_bytes: int = 65536,
):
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
        create_initial_admin(
            seed_session,
            username="scheme_admin",
            email="admin@schemeproof.test",
            password="AdminStrongPassword123!",
            full_name="Platform Admin",
        )

    app_settings = Settings(
        _env_file=None,
        auth_secret_key="test-secret-key-at-least-32-characters-long!!",
        auth_login_rate_limit=auth_login_rate_limit,
        api_protected_rate_limit=api_protected_rate_limit,
        verify_rate_limit=verify_rate_limit,
        max_request_body_bytes=max_request_body_bytes,
    )
    app = create_app(app_settings)

    def _override_get_db():
        with factory() as session:
            yield session

    app.dependency_overrides[get_db] = _override_get_db
    return engine, factory, app_settings, TestClient(app)


@pytest.fixture
def r4_env():
    engine, factory, app_settings, client = _build_r4_test_env()
    try:
        yield client, factory, app_settings
    finally:
        client.app.dependency_overrides.clear()
        engine.dispose()


def _register_and_login_citizen(
    client: TestClient,
    *,
    username: str = "citizen_ravi",
    email: str = "ravi@example.com",
    password: str = "CitizenPass99!",
) -> str:
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "username": username,
            "email": email,
            "password": password,
            "full_name": "Ravi Kumar",
        },
    )
    assert reg.status_code == 201
    login = client.post(
        "/api/v1/auth/login",
        json={"identifier": username, "password": password},
    )
    assert login.status_code == 200
    return login.json()["data"]["access_token"]


def _login_admin(client: TestClient) -> str:
    res = client.post(
        "/api/v1/auth/login",
        json={"identifier": "scheme_admin", "password": "AdminStrongPassword123!"},
    )
    assert res.status_code == 200
    return res.json()["data"]["access_token"]


def test_password_hashing_uses_salted_scrypt_and_constant_time_verify():
    pw = "CitizenStrongPass2026!"
    h1 = hash_password(pw)
    h2 = hash_password(pw)

    assert h1.startswith("scrypt$16384$8$1$")
    assert h1 != h2
    assert pw not in h1
    assert verify_password(pw, h1) is True
    assert verify_password(pw, h2) is True
    assert verify_password("WrongPassword123!", h1) is False
    assert verify_password(pw, "plain-text-hash") is False


def test_citizen_registration_duplicate_rejection_and_no_role_escalation(r4_env):
    client, factory, _ = r4_env

    # Self-service registration succeeds with CITIZEN role and zero hash exposure.
    res = client.post(
        "/api/v1/auth/register",
        json={
            "username": "Lakshmi_AP",
            "email": "Lakshmi@Example.COM",
            "password": "LakshmiPassword12!",
            "full_name": "Lakshmi Devi",
        },
    )
    assert res.status_code == 201
    assert res.headers["cache-control"] == "no-store"
    assert res.headers["x-content-type-options"] == "nosniff"
    assert res.headers["x-frame-options"] == "DENY"

    data = res.json()["data"]
    assert data["username"] == "lakshmi_ap"
    assert data["email"] == "lakshmi@example.com"
    assert data["role"] == "CITIZEN"
    assert "password" not in res.text
    assert "password_hash" not in res.text

    with factory() as session:
        user = session.scalar(select(User).where(User.username == "lakshmi_ap"))
        assert user is not None
        assert user.role == UserRole.CITIZEN
        assert user.password_hash.startswith("scrypt$")

    # Duplicate username and duplicate email both fail with HTTP 409.
    dup_user = client.post(
        "/api/v1/auth/register",
        json={
            "username": "lakshmi_ap",
            "email": "other@example.com",
            "password": "OtherPassword12!",
        },
    )
    assert dup_user.status_code == 409

    dup_email = client.post(
        "/api/v1/auth/register",
        json={
            "username": "another_user",
            "email": "lakshmi@example.com",
            "password": "OtherPassword12!",
        },
    )
    assert dup_email.status_code == 409

    # Attempted role escalation via extra="forbid" -> 422.
    esc = client.post(
        "/api/v1/auth/register",
        json={
            "username": "hacker_01",
            "email": "hacker@example.com",
            "password": "HackerPassword12!",
            "role": "ADMIN",
        },
    )
    assert esc.status_code == 422


def test_login_me_logout_revocation_and_invalid_credentials(r4_env):
    client, _, _ = r4_env
    token = _register_and_login_citizen(client)

    me_res = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me_res.status_code == 200
    assert me_res.headers["cache-control"] == "no-store"
    assert me_res.json()["data"]["username"] == "citizen_ravi"
    assert "password_hash" not in me_res.text

    # Logout revokes JWT server-side.
    logout_res = client.post("/api/v1/auth/logout", headers={"Authorization": f"Bearer {token}"})
    assert logout_res.status_code == 200
    assert logout_res.json()["data"]["revoked"] is True

    post_logout_me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert post_logout_me.status_code == 401

    # Bad password & SQL-injection-like identifier both cleanly return generic 401.
    bad_pw = client.post(
        "/api/v1/auth/login",
        json={"identifier": "citizen_ravi", "password": "WrongPassword99!"},
    )
    assert bad_pw.status_code == 401
    assert bad_pw.json()["error"]["message"] == "Invalid username/email or password."

    sqli = client.post(
        "/api/v1/auth/login",
        json={"identifier": "admin' OR '1'='1", "password": "anything"},
    )
    assert sqli.status_code == 401
    assert sqli.json()["error"]["message"] == "Invalid username/email or password."


@pytest.mark.parametrize(
    "method,path,body",
    [
        ("GET", "/api/v1/admin/overview", None),
        ("GET", "/api/v1/admin/users", None),
        ("PATCH", "/api/v1/admin/users/00000000-0000-0000-0000-000000000001/status", {"is_active": False}),
        (
            "PATCH",
            "/api/v1/admin/schemes/pm-kisan/verification",
            {"verification_status": "VERIFIED"},
        ),
        ("GET", "/api/v1/admin/audit-logs", None),
        ("GET", "/api/v1/auth/me", None),
    ],
)
def test_unauthenticated_access_returns_401_and_citizen_gets_403_on_admin(
    r4_env, method: str, path: str, body: dict | None
):
    client, _, _ = r4_env

    # 1. Missing token -> 401
    unauth = client.request(method, path, json=body)
    assert unauth.status_code == 401

    # 2. Tampered token -> 401
    tampered = client.request(
        method,
        path,
        json=body,
        headers={"Authorization": "Bearer invalid.jwt.signature"},
    )
    assert tampered.status_code == 401

    # 3. Authenticated CITIZEN -> 403 on all /admin/* endpoints
    if path.startswith("/api/v1/admin"):
        citizen_token = _register_and_login_citizen(client, username="cit_rbac", email="cit_rbac@example.com")
        forbid = client.request(
            method,
            path,
            json=body,
            headers={"Authorization": f"Bearer {citizen_token}"},
        )
        assert forbid.status_code == 403


def test_admin_access_and_sanitized_audit_logging(r4_env):
    client, factory, _ = r4_env
    _register_and_login_citizen(client, username="citizen_target", email="target@example.com")
    admin_token = _login_admin(client)
    headers = {"Authorization": f"Bearer {admin_token}"}

    ov = client.get("/api/v1/admin/overview", headers=headers)
    assert ov.status_code == 200
    assert ov.headers["cache-control"] == "no-store"
    ov_data = ov.json()["data"]
    assert ov_data["total_schemes"] == 21
    assert ov_data["admin_users"] == 1
    assert ov_data["citizen_users"] == 1

    users_res = client.get("/api/v1/admin/users", headers=headers)
    assert users_res.status_code == 200
    items = users_res.json()["data"]["items"]
    assert "password_hash" not in users_res.text

    citizen_row = next(u for u in items if u["username"] == "citizen_target")
    admin_row = next(u for u in items if u["username"] == "scheme_admin")

    # Admin cannot deactivate own account -> 400
    self_disable = client.patch(
        f"/api/v1/admin/users/{admin_row['id']}/status",
        json={"is_active": False},
        headers=headers,
    )
    assert self_disable.status_code == 400

    # Admin disables citizen account cleanly -> 200; disabled user login fails -> 401
    disable_res = client.patch(
        f"/api/v1/admin/users/{citizen_row['id']}/status",
        json={"is_active": False},
        headers=headers,
    )
    assert disable_res.status_code == 200
    assert disable_res.json()["data"]["is_active"] is False

    disabled_login = client.post(
        "/api/v1/auth/login",
        json={"identifier": "citizen_target", "password": "CitizenPass99!"},
    )
    assert disabled_login.status_code == 401

    # Admin updates scheme verification status safely without deleting scheme
    scheme_upd = client.patch(
        "/api/v1/admin/schemes/ap-deepam-2-free-lpg/verification",
        json={"verification_status": "PARTIALLY_VERIFIED", "review_note": "Checked G.O. ref"},
        headers=headers,
    )
    assert scheme_upd.status_code == 200
    assert scheme_upd.json()["data"]["slug"] == "ap-deepam-2-free-lpg"

    # Audit logs capture all admin actions cleanly without sensitive passwords/tokens
    logs_res = client.get("/api/v1/admin/audit-logs", headers=headers)
    assert logs_res.status_code == 200
    logs = logs_res.json()["data"]["items"]
    actions = {entry["action"] for entry in logs}
    assert {
        "ADMIN_VIEW_OVERVIEW",
        "ADMIN_LIST_USERS",
        "ADMIN_UPDATE_USER_STATUS",
        "ADMIN_UPDATE_SCHEME_STATUS",
    }.issubset(actions)
    assert "AdminStrongPassword123!" not in logs_res.text
    assert admin_token not in logs_res.text

    with factory() as session:
        count = len(session.scalars(select(AdminAuditLog)).all())
        assert count == 4


def test_rate_limiting_login_and_protected_endpoints_return_429():
    engine, _, _, client = _build_r4_test_env(
        auth_login_rate_limit=3,
        api_protected_rate_limit=5,
    )
    try:
        # Obtain an admin token first before exhausting the IP login rate-limit bucket.
        admin_token = _login_admin(client)
        headers = {"Authorization": f"Bearer {admin_token}"}
        for _ in range(5):
            ok = client.get("/api/v1/admin/audit-logs", headers=headers)
            assert ok.status_code == 200

        blocked_admin = client.get("/api/v1/admin/audit-logs", headers=headers)
        assert blocked_admin.status_code == 429
        assert "retry-after" in {k.lower() for k in blocked_admin.headers}

        # Login rate-limit allows 3 attempts per window (admin login used 1, plus 2 failures = 3).
        for _ in range(2):
            res = client.post(
                "/api/v1/auth/login",
                json={"identifier": "unknown_user", "password": "WrongPassword123!"},
            )
            assert res.status_code == 401

        blocked = client.post(
            "/api/v1/auth/login",
            json={"identifier": "unknown_user", "password": "WrongPassword123!"},
        )
        assert blocked.status_code == 429
        assert "retry-after" in {k.lower() for k in blocked.headers}
        assert blocked.json()["error"]["code"] == "too_many_requests"
    finally:
        client.app.dependency_overrides.clear()
        engine.dispose()


def test_oversized_payload_413_and_invalid_inputs_422():
    engine, _, _, client = _build_r4_test_env(max_request_body_bytes=4096)
    try:
        # Weak password rejected cleanly with 422 and never echoed
        weak = client.post(
            "/api/v1/auth/register",
            json={
                "username": "weak_user",
                "email": "weak@example.com",
                "password": "MyWeakPasswordSecretValue",
            },
        )
        assert weak.status_code == 422
        assert "MyWeakPasswordSecretValue" not in weak.text

        oversized = client.post(
            "/api/v1/auth/register",
            json={
                "username": "big_user",
                "email": "big@example.com",
                "password": "ValidPassword123!",
                "full_name": "A" * 5000,
            },
        )
        assert oversized.status_code == 413
        assert oversized.json()["error"]["code"] == "payload_too_large"
    finally:
        client.app.dependency_overrides.clear()
        engine.dispose()


def test_production_requires_strong_auth_secret_and_create_admin_cli(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("CORS_ORIGINS", "https://schemeproof.example.gov.in")
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://u:p@db:5432/schemeproof")
    monkeypatch.delenv("AUTH_SECRET_KEY", raising=False)
    with pytest.raises(ValidationError, match="AUTH_SECRET_KEY"):
        Settings(_env_file=None)

    monkeypatch.setenv("AUTH_SECRET_KEY", "too-short-key")
    with pytest.raises(ValidationError, match="at least 32 characters"):
        Settings(_env_file=None)

    # create_admin CLI reads INITIAL_ADMIN_* env vars cleanly against a dev SQLite DB
    db_file = tmp_path / "cli_admin.db"
    env = os.environ.copy()
    env.pop("DATABASE_URL", None)
    env["APP_ENV"] = "development"
    env["INITIAL_ADMIN_USERNAME"] = "cli_admin_01"
    env["INITIAL_ADMIN_EMAIL"] = "cli_admin@example.gov.in"
    env["INITIAL_ADMIN_PASSWORD"] = "CliAdminStrong99!"
    backend_dir = Path(__file__).resolve().parents[1]

    proc = subprocess.run(
        [sys.executable, "-m", "app.db.create_admin", "--sqlite-path", str(db_file)],
        cwd=str(backend_dir),
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    assert "Created ADMIN account 'cli_admin_01'" in proc.stdout
    assert "CliAdminStrong99!" not in proc.stdout

    # Also verify token tampering rejection
    s = Settings(_env_file=None, auth_secret_key="a" * 36)
    wrong_s = Settings(_env_file=None, auth_secret_key="b" * 36)
    tok, _ = create_access_token(
        user_id=User(id=None, username="u", email="u@e.co", password_hash="x", role=UserRole.ADMIN).id
        or __import__("uuid").uuid4(),
        username="u",
        role=UserRole.ADMIN,
        app_settings=s,
    )
    with pytest.raises(Exception):
        from app.security import decode_access_token

        decode_access_token(tok, app_settings=wrong_s)


def test_persistent_jwt_revocation_survives_memory_cache_clear(r4_env):
    from app.models import RevokedToken
    from app.security import tokens as token_mod

    client, factory, _ = r4_env
    token = _register_and_login_citizen(client, username="persist_user", email="persist@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    me_before = client.get("/api/v1/auth/me", headers=headers)
    assert me_before.status_code == 200

    logout_res = client.post("/api/v1/auth/logout", headers=headers)
    assert logout_res.status_code == 200
    assert logout_res.json()["data"]["revoked"] is True

    # Simulate process restart by wiping the in-memory revocation dictionary.
    with token_mod._REVOKED_LOCK:
        token_mod._REVOKED_TOKENS.clear()

    with factory() as session:
        rows = list(session.scalars(select(RevokedToken)).all())
        assert len(rows) >= 1

    # Token must remain rejected strictly via DB persistence.
    me_after = client.get("/api/v1/auth/me", headers=headers)
    assert me_after.status_code == 401


def test_admin_audit_log_redacts_sensitive_pii_digits(r4_env):
    client, _, _ = r4_env
    admin_token = _login_admin(client)
    headers = {"Authorization": f"Bearer {admin_token}"}

    upd = client.patch(
        "/api/v1/admin/schemes/ap-deepam-2-free-lpg/verification",
        json={
            "verification_status": "PARTIALLY_VERIFIED",
            "review_note": "Caller gave Aadhaar 1234 5678 9012 mobile 9876543210 OTP 445566",
        },
        headers=headers,
    )
    assert upd.status_code == 200

    logs_res = client.get("/api/v1/admin/audit-logs", headers=headers)
    assert logs_res.status_code == 200
    assert "1234 5678 9012" not in logs_res.text
    assert "9876543210" not in logs_res.text
    assert "445566" not in logs_res.text
    assert "[redacted-digits]" in logs_res.text
    assert "[redacted-code]" in logs_res.text


def test_verify_endpoint_rate_limiting_returns_429():
    engine, _, _, client = _build_r4_test_env(verify_rate_limit=5)
    try:
        payload = {
            "message": "PM-KISAN provides ₹6,000 per year in three installments. Check https://pmkisan.gov.in/",
            "channel": "WHATSAPP",
            "language": "en",
        }
        for _ in range(5):
            ok = client.post("/api/v1/verify", json=payload)
            assert ok.status_code == 200

        blocked = client.post("/api/v1/verify", json=payload)
        assert blocked.status_code == 429
        assert "retry-after" in {k.lower() for k in blocked.headers}
        assert blocked.json()["error"]["code"] == "too_many_requests"
    finally:
        client.app.dependency_overrides.clear()
        engine.dispose()
