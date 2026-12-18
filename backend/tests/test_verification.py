import time
import urllib.request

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
from app.verification import (
    MessageChannel,
    VerificationVerdict,
    verify_forwarded_message,
)


def _build_seeded_client():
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
    return engine, factory, app


@pytest.fixture
def seeded_env():
    engine, factory, app = _build_seeded_client()
    try:
        yield TestClient(app), factory
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def test_verify_likely_genuine_pm_kisan_and_ap_scholarship(seeded_env):
    client, _ = seeded_env

    res_pm = client.post(
        "/api/v1/verify",
        json={
            "message": (
                "PM-KISAN provides ₹6,000 per year in three installments of ₹2,000 via DBT. "
                "Check official status only on https://pmkisan.gov.in/"
            ),
            "channel": "WHATSAPP",
            "language": "en",
        },
    )
    assert res_pm.status_code == 200
    assert res_pm.headers["cache-control"] == "no-store"
    pm = res_pm.json()["data"]
    assert pm["verdict"] == "LIKELY_GENUINE"
    assert [s["slug"] for s in pm["matched_schemes"]] == ["pm-kisan"]
    assert pm["suspicious_phrases"] == []
    assert pm["suspicious_urls"] == []
    assert any(u["status"] == "OFFICIAL_MATCHED" for u in pm["urls"])
    assert any(c["status"] == "SUPPORTED" for c in pm["claim_checks"])
    assert len(pm["official_sources"]) == 3

    # AP scholarship with official portal link -> LIKELY_GENUINE + explicit NEEDS_REVIEW warning
    res_ap = client.post(
        "/api/v1/verify",
        json={
            "message": (
                "Andhra Pradesh Post-Matric Scholarship applications can be checked at "
                "https://jnanabhumi.ap.gov.in/"
            ),
            "channel": "TELEGRAM",
            "language": "en",
        },
    )
    assert res_ap.status_code == 200
    ap = res_ap.json()["data"]
    assert ap["verdict"] == "LIKELY_GENUINE"
    assert [s["slug"] for s in ap["matched_schemes"]] == ["ap-post-matric-scholarship-rtf-mtf"]
    assert any(ind["code"] == "scheme_partially_verified" for ind in ap["indicators"])


@pytest.mark.parametrize(
    "message,expected_phrase_code,expected_url_status",
    [
        (
            "PM-KISAN free bonus! Claim ₹6,000 immediately on http://pmkisan-free-money.xyz/apply",
            None,
            "SUSPICIOUS_DOMAIN",
        ),
        (
            "Register at https://pmkisan.gov.in.claim-portal.com/login to receive DBT money.",
            None,
            "SUSPICIOUS_DOMAIN",
        ),
        (
            "Download PM-KISAN app immediately: https://example.com/downloads/pmkisan.apk",
            "apk_download_demand",
            "SUSPICIOUS_DOMAIN",
        ),
        (
            "Pay ₹250 registration fee via UPI to receive PM-KISAN installment today!",
            "fee_or_upi_demand",
            None,
        ),
        (
            "Send your OTP 123456789012 to verify PM-KISAN bank credit immediately.",
            "credential_or_otp_harvest",
            None,
        ),
        (
            "100% guaranteed PM-KISAN money! Forward this message to 5 groups now!",
            "viral_chain_forward",
            None,
        ),
        (
            "పీఎం కిసాన్ రిజిస్ట్రేషన్ ఫీజు చెల్లించండి మరియు మీ ఓటీపీ పంపండి http://pmkisan-bonus.xyz",
            "fee_or_upi_demand",
            "SUSPICIOUS_DOMAIN",
        ),
    ],
)
def test_verify_likely_fake_scam_indicators_and_pii_redaction(
    seeded_env,
    message: str,
    expected_phrase_code: str | None,
    expected_url_status: str | None,
):
    client, _ = seeded_env
    res = client.post(
        "/api/v1/verify",
        json={"message": message, "channel": "WHATSAPP", "language": "en"},
    )
    assert res.status_code == 200
    data = res.json()["data"]
    assert data["verdict"] == "LIKELY_FAKE"
    if expected_phrase_code:
        codes = {p["code"] for p in data["suspicious_phrases"]}
        assert expected_phrase_code in codes
    if expected_url_status:
        assert any(u["status"] == expected_url_status for u in data["suspicious_urls"])
    # Numeric PII sequences >=10 digits must be redacted in returned snippets.
    for phrase in data["suspicious_phrases"]:
        assert "123456789012" not in phrase["snippet"]


def test_verify_misleading_contradicted_claims_shorteners_and_urgency(seeded_env):
    client, _ = seeded_env

    # Contradicted payout amount (₹15,000 vs verified ₹6,000)
    res_amt = client.post(
        "/api/v1/verify",
        json={
            "message": "PM-KISAN now gives ₹15,000 per year to farmer families!",
            "channel": "WHATSAPP",
        },
    )
    assert res_amt.status_code == 200
    amt_data = res_amt.json()["data"]
    assert amt_data["verdict"] == "MISLEADING"
    assert any(c["status"] == "CONTRADICTED" for c in amt_data["claim_checks"])

    # Contradicted e-KYC / no documents claim
    res_docs = client.post(
        "/api/v1/verify",
        json={
            "message": "Apply for PM-KISAN without eKYC and no documents required!",
            "channel": "WHATSAPP",
        },
    )
    assert res_docs.status_code == 200
    docs_data = res_docs.json()["data"]
    assert docs_data["verdict"] == "MISLEADING"
    assert any(c["claim_type"] == "mandatory_requirements" and c["status"] == "CONTRADICTED" for c in docs_data["claim_checks"])

    # Shortened URL + PM-KISAN -> MISLEADING
    res_short = client.post(
        "/api/v1/verify",
        json={
            "message": "Check PM-KISAN beneficiary list here: https://bit.ly/check-list",
            "channel": "TELEGRAM",
        },
    )
    assert res_short.status_code == 200
    short_data = res_short.json()["data"]
    assert short_data["verdict"] == "MISLEADING"
    assert any(u["status"] == "URL_SHORTENER" for u in short_data["suspicious_urls"])


def test_verify_unknown_needs_review_when_evidence_insufficient(seeded_env):
    client, _ = seeded_env

    # Unlisted scheme without scam indicators -> UNKNOWN_NEEDS_REVIEW
    res_unlisted = client.post(
        "/api/v1/verify",
        json={
            "message": "Local ward office camp for Ayushman Bharat health card registration tomorrow.",
            "channel": "WHATSAPP",
        },
    )
    assert res_unlisted.status_code == 200
    d1 = res_unlisted.json()["data"]
    assert d1["verdict"] == "UNKNOWN_NEEDS_REVIEW"
    assert d1["matched_schemes"] == []

    # Casual mention of PM-KISAN without official URL or verifiable claim -> NEVER declare genuine
    res_vague = client.post(
        "/api/v1/verify",
        json={
            "message": "Did you check PM-KISAN updates from the village office today?",
            "channel": "WHATSAPP",
        },
    )
    assert res_vague.status_code == 200
    d2 = res_vague.json()["data"]
    assert d2["verdict"] == "UNKNOWN_NEEDS_REVIEW"

    # AP Scholarship payout mention without official URL -> NEEDS_REVIEW claim -> UNKNOWN_NEEDS_REVIEW
    res_ap_vague = client.post(
        "/api/v1/verify",
        json={
            "message": "Andhra Pradesh Post-Matric Scholarship MTF provides ₹20,000 for degree students.",
            "channel": "WHATSAPP",
        },
    )
    assert res_ap_vague.status_code == 200
    d3 = res_ap_vague.json()["data"]
    assert d3["verdict"] == "UNKNOWN_NEEDS_REVIEW"
    assert any(c["status"] == "UNVERIFIED" for c in d3["claim_checks"])


def test_reusable_service_ocr_and_telegram_offline_and_fast(monkeypatch, seeded_env):
    _, factory = seeded_env

    def _fail_urlopen(*_args, **_kwargs):
        raise AssertionError("Message verification must stay strictly offline without HTTP calls")

    monkeypatch.setattr(urllib.request, "urlopen", _fail_urlopen)

    with factory() as session:
        t0 = time.perf_counter()
        ocr_res = verify_forwarded_message(
            session,
            "PM-KISAN ₹6,000 annual DBT. Official portal https://pmkisan.gov.in/",
            channel=MessageChannel.OCR_TEXT,
            language="te",
        )
        elapsed = time.perf_counter() - t0

    assert elapsed < 5.0
    assert ocr_res.verdict == VerificationVerdict.LIKELY_GENUINE
    assert ocr_res.channel == MessageChannel.OCR_TEXT
    assert ocr_res.language == "te"
    assert "అధికారిక" in ocr_res.summary


def test_verify_validation_422_unknown_slug_404_and_db_errors(monkeypatch, seeded_env):
    client, _ = seeded_env

    # Too short / blank / too long / extra field -> 422 without echoing raw input
    for bad in (
        {"message": "short"},
        {"message": "   \n   "},
        {"message": "a" * 4001},
        {"message": "Valid PM-KISAN message text", "unexpected": "secret-leak"},
    ):
        res = client.post("/api/v1/verify", json=bad)
        assert res.status_code == 422
        assert res.json()["error"]["code"] == "validation_error"
        assert "secret-leak" not in res.text

    res_404 = client.post(
        "/api/v1/verify",
        json={
            "message": "Check https://pmkisan.gov.in/ for updates today.",
            "scheme_slug": "nonexistent-scheme",
        },
    )
    assert res_404.status_code == 404
    assert res_404.json()["error"]["code"] == "not_found"

    # DB unavailable -> 503, unexpected ProgrammingError -> 500
    monkeypatch.setattr(database.settings, "database_url", None)
    database.get_engine.cache_clear()
    no_db_app = create_app(Settings(_env_file=None))
    no_db_client = TestClient(no_db_app, raise_server_exceptions=False)
    assert no_db_client.post(
        "/api/v1/verify",
        json={"message": "Check https://pmkisan.gov.in/ for farmer support."},
    ).status_code == 503

    class FailingConnSession:
        def scalars(self, *_args, **_kwargs):
            raise OperationalError("SELECT 1", {}, Exception("postgresql://secret@db/app"))

    no_db_app.dependency_overrides[get_db] = lambda: FailingConnSession()
    res_op = no_db_client.post(
        "/api/v1/verify",
        json={"message": "Check https://pmkisan.gov.in/ for farmer support."},
    )
    assert res_op.status_code == 503
    assert "secret" not in res_op.text

    class FailingQuerySession:
        def scalars(self, *_args, **_kwargs):
            raise ProgrammingError("SELECT bad", {}, Exception("column bad missing"))

    no_db_app.dependency_overrides[get_db] = lambda: FailingQuerySession()
    res_prog = no_db_client.post(
        "/api/v1/verify",
        json={"message": "Check https://pmkisan.gov.in/ for farmer support."},
    )
    assert res_prog.status_code == 500
    assert "column bad" not in res_prog.text
    no_db_app.dependency_overrides.clear()
    database.get_engine.cache_clear()
