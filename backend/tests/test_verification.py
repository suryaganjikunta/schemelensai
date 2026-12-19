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
    extract_currency_mentions,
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


def test_phase1_unverified_claim_and_no_url_never_likely_genuine(seeded_env):
    client, _ = seeded_env

    # 1. PARTIALLY_VERIFIED scheme + official URL + unverified rupee claim MUST NOT become LIKELY_GENUINE.
    res_unverified = client.post(
        "/api/v1/verify",
        json={
            "message": (
                "AP Post-Matric Scholarship provides ₹90,000 bonus to degree students! "
                "Check https://jnanabhumi.ap.gov.in/"
            ),
            "channel": "WHATSAPP",
            "language": "en",
        },
    )
    assert res_unverified.status_code == 200
    d_unv = res_unverified.json()["data"]
    assert d_unv["verdict"] == "UNKNOWN_NEEDS_REVIEW"
    assert any(c["status"] == "UNVERIFIED" for c in d_unv["claim_checks"])

    # 2. URL-less forward mentioning a verified amount MUST NOT default to LIKELY_GENUINE.
    res_no_url = client.post(
        "/api/v1/verify",
        json={
            "message": "PM-KISAN provides ₹6,000 per year to eligible farmer families.",
            "channel": "WHATSAPP",
            "language": "en",
        },
    )
    assert res_no_url.status_code == 200
    d_no_url = res_no_url.json()["data"]
    assert d_no_url["verdict"] == "UNKNOWN_NEEDS_REVIEW"
    assert any(ind["code"] == "no_official_url_present" for ind in d_no_url["indicators"])


def test_phase1_mixed_genuine_and_fraud_content_caught(seeded_env):
    client, _ = seeded_env

    # Mixed official portal link + fee/scam phrase -> LIKELY_FAKE
    res_mixed_scam = client.post(
        "/api/v1/verify",
        json={
            "message": (
                "PM-KISAN ₹6,000 scheme portal https://pmkisan.gov.in/ — pay ₹199 registration fee via UPI "
                "or scan QR code to receive instant payout."
            ),
            "channel": "WHATSAPP",
            "language": "en",
        },
    )
    assert res_mixed_scam.status_code == 200
    d_scam = res_mixed_scam.json()["data"]
    assert d_scam["verdict"] == "LIKELY_FAKE"

    # Mixed official link + unverified external link -> MISLEADING
    res_mixed_ext = client.post(
        "/api/v1/verify",
        json={
            "message": (
                "PM-KISAN gives ₹6,000 via https://pmkisan.gov.in/ — complete fast form on "
                "https://fasthelperportal.com/kisan-form"
            ),
            "channel": "TELEGRAM",
            "language": "en",
        },
    )
    assert res_mixed_ext.status_code == 200
    assert res_mixed_ext.json()["data"]["verdict"] == "MISLEADING"

    # Unverified urban farmland exemption without URL -> MISLEADING (never LIKELY_GENUINE)
    res_city = client.post(
        "/api/v1/verify",
        json={
            "message": "Urban apartment owners without farmland can apply for PM-KISAN ₹6,000 under city farmer category.",
            "channel": "OCR_TEXT",
            "language": "en",
        },
    )
    assert res_city.status_code == 200
    assert res_city.json()["data"]["verdict"] == "MISLEADING"

    # Unofficial chain notice without URL -> LIKELY_FAKE
    res_chain = client.post(
        "/api/v1/verify",
        json={
            "message": "Forward this notice to 7 WhatsApp groups right now and get PM-KISAN ₹6,000 deposited.",
            "channel": "WHATSAPP",
            "language": "en",
        },
    )
    assert res_chain.status_code == 200
    assert res_chain.json()["data"]["verdict"] == "LIKELY_FAKE"
    assert any(p["code"] == "viral_chain_forward" for p in res_chain.json()["data"]["suspicious_phrases"])


def test_phase1_negation_aware_cyber_advisories_not_flagged(seeded_env):
    client, _ = seeded_env

    # English cyber-safety advisory with official URL -> LIKELY_GENUINE with zero false phrase alerts
    res_en_adv = client.post(
        "/api/v1/verify",
        json={
            "message": (
                "Official advisory: PM-KISAN never charges a registration fee and officials never ask "
                "to share your OTP or ATM PIN. Verify status only on https://pmkisan.gov.in/"
            ),
            "channel": "WHATSAPP",
            "language": "en",
        },
    )
    assert res_en_adv.status_code == 200
    d_en = res_en_adv.json()["data"]
    assert d_en["verdict"] == "LIKELY_GENUINE"
    assert d_en["suspicious_phrases"] == []

    # Telugu advisory using post-verbal negation ("చెల్లించవద్దు", "చెప్పకండి") -> LIKELY_GENUINE
    res_te_adv = client.post(
        "/api/v1/verify",
        json={
            "message": (
                "అధికారిక సూచన: పీఎం కిసాన్ రిజిస్ట్రేషన్ ఫీజు చెల్లించవద్దు మరియు మీ ఓటీపీ ఎవరికీ చెప్పకండి. "
                "వివరాలకు https://pmkisan.gov.in/ చూడండి."
            ),
            "channel": "WHATSAPP",
            "language": "te",
        },
    )
    assert res_te_adv.status_code == 200
    d_te = res_te_adv.json()["data"]
    assert d_te["verdict"] == "LIKELY_GENUINE"
    assert d_te["suspicious_phrases"] == []

    # URL-less general cyber-safety advisory -> UNKNOWN_NEEDS_REVIEW (must NOT trigger LIKELY_FAKE)
    res_generic_adv = client.post(
        "/api/v1/verify",
        json={
            "message": (
                "Cyber safety notice: Never pay any registration fee via UPI or share your OTP for welfare benefits. "
                "Report fraud on helpline 1930."
            ),
            "channel": "WHATSAPP",
            "language": "en",
        },
    )
    assert res_generic_adv.status_code == 200
    assert res_generic_adv.json()["data"]["verdict"] == "UNKNOWN_NEEDS_REVIEW"

    # Adversarial negation bypass ("Do not miss out! Pay ₹199 registration fee") MUST still flag LIKELY_FAKE
    res_bypass = client.post(
        "/api/v1/verify",
        json={
            "message": "Do not miss out! Pay ₹199 registration fee via UPI to get PM-KISAN money today!",
            "channel": "WHATSAPP",
            "language": "en",
        },
    )
    assert res_bypass.status_code == 200
    assert res_bypass.json()["data"]["verdict"] == "LIKELY_FAKE"


def test_phase1_obfuscated_text_and_url_hardening(seeded_env):
    client, _ = seeded_env

    # Zero-width chars + styled Unicode font + WhatsApp header + defanged URL
    obfuscated = (
        "Forwarded many times\n"
        "[18/12/2026, 9:41 PM] Agent: "
        "\U0001d414\U0001d411\U0001d406\U0001d404\U0001d40d\U0001d413 PM-KISAN "
        "pay f\u200be\u200be ₹199 via UPI and send O\u200bT\u200bP at hxxps://pmkisan-free[.]xyz/apply"
    )
    res_obf = client.post("/api/v1/verify", json={"message": obfuscated, "channel": "OCR_TEXT"})
    assert res_obf.status_code == 200
    d_obf = res_obf.json()["data"]
    assert d_obf["verdict"] == "LIKELY_FAKE"
    assert any(u["status"] == "SUSPICIOUS_DOMAIN" for u in d_obf["suspicious_urls"])

    # Cyrillic homoglyph domain ('і' U+0456 inside pmkіsan.gov.in)
    res_homo = client.post(
        "/api/v1/verify",
        json={
            "message": "Verify PM-KISAN status immediately at https://pmk\u0456san.gov.in/apply",
            "channel": "WHATSAPP",
        },
    )
    assert res_homo.status_code == 200
    assert res_homo.json()["data"]["verdict"] == "LIKELY_FAKE"

    # Typosquatting official domain (pmkisaan.org)
    res_typo = client.post(
        "/api/v1/verify",
        json={
            "message": "Register PM-KISAN eKYC online at https://pmkisaan.org/login",
            "channel": "TELEGRAM",
        },
    )
    assert res_typo.status_code == 200
    assert res_typo.json()["data"]["verdict"] == "LIKELY_FAKE"

    # Open redirect wrapper hiding malicious external domain
    res_redir = client.post(
        "/api/v1/verify",
        json={
            "message": "PM-KISAN update link: https://example.org/out?next=https://evil-claim.com/kisan",
            "channel": "WHATSAPP",
        },
    )
    assert res_redir.status_code == 200
    assert res_redir.json()["data"]["verdict"] == "LIKELY_FAKE"


def test_phase1_new_scam_patterns_pii_redaction_and_telugu_pib_precision(seeded_env):
    client, _ = seeded_env

    # QR / UPI collect scam + unofficial mobile contact with digit redaction
    res_qr = client.post(
        "/api/v1/verify",
        json={
            "message": (
                "Scan the QR code to receive ₹6,000 PM-KISAN bonus or call agent +91 98765 43210 on WhatsApp."
            ),
            "channel": "WHATSAPP",
        },
    )
    assert res_qr.status_code == 200
    d_qr = res_qr.json()["data"]
    assert d_qr["verdict"] == "LIKELY_FAKE"
    codes = {p["code"] for p in d_qr["suspicious_phrases"]}
    assert "qr_or_upi_collect_scam" in codes
    assert "unofficial_phone_scam" in codes
    for term in d_qr["highlighted_terms"]:
        assert "98765" not in term and "43210" not in term
    for p in d_qr["suspicious_phrases"]:
        assert "98765" not in p["snippet"] and "43210" not in p["snippet"]

    # Telugu PIB notice must match strictly pm-kisan (never pull in 8 unrelated schemes) -> LIKELY_GENUINE
    res_te_pib = client.post(
        "/api/v1/verify",
        json={
            "message": (
                "అధికారిక పీఐబీ సమాచారం: పీఎం కిసాన్ ₹2,000 వాయిదా నేరుగా రైతుల ఆధార్ అనుసంధాన "
                "బ్యాంకు ఖాతాలో జమ అవుతుంది. https://www.pib.gov.in/PressReleasePage.aspx?PRID=2105889"
            ),
            "channel": "WHATSAPP",
            "language": "te",
        },
    )
    assert res_te_pib.status_code == 200
    d_pib = res_te_pib.json()["data"]
    assert d_pib["verdict"] == "LIKELY_GENUINE"
    assert [s["slug"] for s in d_pib["matched_schemes"]] == ["pm-kisan"]


def test_phase1_valid_non_gov_db_portals_and_21_scheme_lookalikes(seeded_env):
    client, _ = seeded_env

    # Official DB-registered .org.in portal for MUDRA stays LIKELY_GENUINE
    res_mudra = client.post(
        "/api/v1/verify",
        json={
            "message": "Check Pradhan Mantri MUDRA Yojana loan categories at https://www.mudra.org.in/",
            "channel": "WEB_PASTE",
        },
    )
    assert res_mudra.status_code == 200
    assert res_mudra.json()["data"]["verdict"] == "LIKELY_GENUINE"

    # Spoofed lookalike domain for another one of the 21 catalog schemes (PM Surya Ghar) -> LIKELY_FAKE
    res_surya_fake = client.post(
        "/api/v1/verify",
        json={
            "message": "Apply for rooftop solar subsidy on https://pmsuryaghar-apply-free.com/form",
            "channel": "WHATSAPP",
        },
    )
    assert res_surya_fake.status_code == 200
    d_surya = res_surya_fake.json()["data"]
    assert d_surya["verdict"] == "LIKELY_FAKE"
    assert [s["slug"] for s in d_surya["matched_schemes"]] == ["pm-surya-ghar"]
    assert any(u["status"] == "SUSPICIOUS_DOMAIN" for u in d_surya["suspicious_urls"])


def test_phase2_indian_currency_units_and_equivalent_amounts(seeded_env):
    client, _ = seeded_env

    # 1. Unit parser tests across EN/TE/HI formats + range propagation + negative headcount guard
    sample = (
        "Amounts: ₹10,000, ₹2,00,000, ₹2 lakh, ₹2.50 lakh, ₹5 crore, ₹10k, ₹2L, "
        "₹5–₹10 lakh, ₹2 లక్షలు, ₹6 వేలు, ₹1 కోటి, ₹2 लाख, ₹5 करोड़, ₹10 हजार. "
        "Reached 10 lakh farmers nationwide."
    )
    amounts = [m.amount_inr for m in extract_currency_mentions(sample)]
    assert amounts == [
        10_000,
        200_000,
        200_000,
        250_000,
        50_000_000,
        10_000,
        200_000,
        500_000,
        1_000_000,
        200_000,
        6_000,
        10_000_000,
        200_000,
        50_000_000,
        10_000,
    ]

    # 2. Equivalent amounts vs lakh formats in DB -> LIKELY_GENUINE + SUPPORTED
    equivalent_cases = [
        "PMJDY offers zero-balance accounts with ₹2,00,000 accidental insurance cover: https://pmjdy.gov.in/",
        "PM Vishwakarma provides ₹15k toolkit e-voucher and collateral-free credit up to ₹3,00,000 at https://pmvishwakarma.gov.in/",
        "Sukanya Samriddhi Yojana (SSY) allows deposits from ₹250 up to ₹1.5 lakh per financial year on https://www.nsiindia.gov.in/",
        "Pradhan Mantri MUDRA Yojana provides business loans up to ₹20,00,000 without collateral: https://www.mudra.org.in/",
        "ప్రధానమంత్రి జన్ ధన్ యోజన (PMJDY) కింద ₹2 లక్షల ప్రమాద బీమా సదుపాయం: https://pmjdy.gov.in/",
        "प्रधानमंत्री जन धन योजना (PMJDY) में ₹2 लाख का दुर्घटना बीमा: https://pmjdy.gov.in/",
    ]
    for msg in equivalent_cases:
        res = client.post("/api/v1/verify", json={"message": msg, "channel": "WHATSAPP"})
        assert res.status_code == 200
        data = res.json()["data"]
        assert data["verdict"] == "LIKELY_GENUINE", f"Failed for: {msg} -> {data}"
        assert any(c["status"] == "SUPPORTED" for c in data["claim_checks"])


def test_phase2_frequency_scope_and_threshold_verification(seeded_env):
    client, _ = seeded_env

    # 1. GEN-009 regression: ₹10,000 monthly pension exclusion rule must stay LIKELY_GENUINE
    res_gen009 = client.post(
        "/api/v1/verify",
        json={
            "message": (
                "Retired pensioners drawing ₹10,000 or more per month (excluding Group D/MTS employees) "
                "are ineligible under PM-KISAN exclusion norms: https://pmkisan.gov.in/"
            ),
            "channel": "WEB_PASTE",
        },
    )
    assert res_gen009.status_code == 200
    d009 = res_gen009.json()["data"]
    assert d009["verdict"] == "LIKELY_GENUINE"
    assert any(
        c["claim_type"] == "eligibility_threshold" and c["status"] == "SUPPORTED"
        for c in d009["claim_checks"]
    )

    # 2. Wrong pension exclusion threshold -> MISLEADING + CONTRADICTED
    res_bad_thresh = client.post(
        "/api/v1/verify",
        json={
            "message": (
                "Retired pensioners drawing ₹25,000 per month are excluded from PM-KISAN: https://pmkisan.gov.in/"
            ),
            "channel": "WHATSAPP",
        },
    )
    assert res_bad_thresh.status_code == 200
    assert res_bad_thresh.json()["data"]["verdict"] == "MISLEADING"
    assert any(
        c["claim_type"] == "eligibility_threshold" and c["status"] == "CONTRADICTED"
        for c in res_bad_thresh.json()["data"]["claim_checks"]
    )

    # 3. Benefit frequency contradictions (monthly / one-time PM-KISAN) -> MISLEADING
    for bad_freq_msg in (
        "PM-KISAN sends ₹2,000 every month to registered farmers! https://pmkisan.gov.in/",
        "PM-KISAN pays a ₹6,000 one-time bonus to farmers! https://pmkisan.gov.in/",
    ):
        res_freq = client.post("/api/v1/verify", json={"message": bad_freq_msg, "channel": "WHATSAPP"})
        assert res_freq.status_code == 200
        df = res_freq.json()["data"]
        assert df["verdict"] == "MISLEADING"
        assert any(
            c["claim_type"] == "benefit_frequency" and c["status"] == "CONTRADICTED"
            for c in df["claim_checks"]
        )

    # 4. APY genuine monthly pension must stay LIKELY_GENUINE
    res_apy_ok = client.post(
        "/api/v1/verify",
        json={
            "message": (
                "Atal Pension Yojana provides ₹5,000 monthly pension starting at age 60. "
                "Details at https://npscra.nsdl.co.in/scheme-details.php"
            ),
            "channel": "WHATSAPP",
        },
    )
    assert res_apy_ok.status_code == 200
    assert res_apy_ok.json()["data"]["verdict"] == "LIKELY_GENUINE"

    # 5. Per-family vs per-individual scope contradiction
    res_scope = client.post(
        "/api/v1/verify",
        json={
            "message": (
                "Both spouses registered separately can each collect ₹6,000 under PM-KISAN: https://pmkisan.gov.in/"
            ),
            "channel": "WHATSAPP",
        },
    )
    assert res_scope.status_code == 200
    assert res_scope.json()["data"]["verdict"] == "MISLEADING"
    assert any(
        c["claim_type"] == "benefit_scope" and c["status"] == "CONTRADICTED"
        for c in res_scope.json()["data"]["claim_checks"]
    )

    # 6. Verified age-rule contradictions
    for age_bad_msg in (
        "Citizens can join Atal Pension Yojana up to age 55 at https://npscra.nsdl.co.in/scheme-details.php",
        "PMJJBY has no age limit for enrollment! Check https://jansuraksha.gov.in/",
    ):
        res_age = client.post("/api/v1/verify", json={"message": age_bad_msg, "channel": "TELEGRAM"})
        assert res_age.status_code == 200
        assert res_age.json()["data"]["verdict"] == "MISLEADING"
        assert any(
            c["claim_type"] == "eligibility_condition" and c["status"] == "CONTRADICTED"
            for c in res_age.json()["data"]["claim_checks"]
        )

    # 7. Verified state domicile contradiction
    res_dom = client.post(
        "/api/v1/verify",
        json={
            "message": (
                "Out-of-state students are eligible for AP Post-Matric Scholarship via https://jnanabhumi.ap.gov.in/"
            ),
            "channel": "WHATSAPP",
        },
    )
    assert res_dom.status_code == 200
    assert res_dom.json()["data"]["verdict"] == "MISLEADING"
    assert any(
        c["claim_type"] == "eligibility_condition" and c["status"] == "CONTRADICTED"
        for c in res_dom.json()["data"]["claim_checks"]
    )

    # 8. MGNREGA work-day statutory check (100 days SUPPORTED vs 250 days CONTRADICTED)
    res_mgn_ok = client.post(
        "/api/v1/verify",
        json={
            "message": "MGNREGA provides 100 days of guaranteed employment per rural household: https://nrega.nic.in/",
            "channel": "WEB_PASTE",
        },
    )
    assert res_mgn_ok.status_code == 200
    assert res_mgn_ok.json()["data"]["verdict"] == "LIKELY_GENUINE"
    assert any(
        c["claim_type"] == "benefit_entitlement" and c["status"] == "SUPPORTED"
        for c in res_mgn_ok.json()["data"]["claim_checks"]
    )

    res_mgn_bad = client.post(
        "/api/v1/verify",
        json={
            "message": "MGNREGA guarantees 250 days of wage employment per year: https://nrega.nic.in/",
            "channel": "WHATSAPP",
        },
    )
    assert res_mgn_bad.status_code == 200
    assert res_mgn_bad.json()["data"]["verdict"] == "MISLEADING"


def test_phase2_legitimate_charges_vs_fraudulent_fees(seeded_env):
    client, _ = seeded_env

    # 1. Legitimate verified premiums via bank auto-debit stay LIKELY_GENUINE
    for legit_msg in (
        "Pay ₹436 annual premium via bank auto-debit for PMJJBY ₹2 lakh life cover at https://jansuraksha.gov.in/",
        "Pay ₹20/year annual premium via bank auto-debit under PMSBY for ₹2 lakh cover: https://jansuraksha.gov.in/",
    ):
        res = client.post("/api/v1/verify", json={"message": legit_msg, "channel": "WEB_PASTE"})
        assert res.status_code == 200
        data = res.json()["data"]
        assert data["verdict"] == "LIKELY_GENUINE", f"False positive on legit charge: {data}"
        assert data["suspicious_phrases"] == []
        assert any(
            c["claim_type"] == "official_charge" and c["status"] == "SUPPORTED"
            for c in data["claim_checks"]
        )

    # 2. Wrong official premium -> MISLEADING
    res_bad_prem = client.post(
        "/api/v1/verify",
        json={
            "message": "PMJJBY annual premium is ₹999/year via bank auto-debit at https://jansuraksha.gov.in/",
            "channel": "WHATSAPP",
        },
    )
    assert res_bad_prem.status_code == 200
    assert res_bad_prem.json()["data"]["verdict"] == "MISLEADING"
    assert any(
        c["claim_type"] == "official_charge" and c["status"] == "CONTRADICTED"
        for c in res_bad_prem.json()["data"]["claim_checks"]
    )

    # 3. Fraudulent charges (UPI premium, processing charge, service tax, hidden handling fee) -> LIKELY_FAKE
    for scam_msg in (
        "Pay ₹436 via UPI to our agent to activate PMJJBY cover at https://jansuraksha.gov.in/",
        "PM-KISAN clearance requires ₹150 processing charge and service tax of ₹99 today!",
        "Pay ₹100 hidden handling fee and token deposit of ₹50 to unlock PMJDY account.",
    ):
        res_scam = client.post("/api/v1/verify", json={"message": scam_msg, "channel": "WHATSAPP"})
        assert res_scam.status_code == 200
        sd = res_scam.json()["data"]
        assert sd["verdict"] == "LIKELY_FAKE"
        assert any(p["code"] == "fee_or_upi_demand" for p in sd["suspicious_phrases"])

    # 4. Legitimate RTF tuition/examination fee reimbursement & zero-charge notice must not trigger scam flag
    for safe_fee_msg in (
        "AP Post-Matric Scholarship RTF covers eligible tuition fee and examination fee reimbursement on https://jnanabhumi.ap.gov.in/",
        "PM-KISAN grievance redressal and self-registration status updates are processed officially on https://pmkisan.gov.in/ without charging applicants any processing charges.",
    ):
        res_safe = client.post(
            "/api/v1/verify",
            json={"message": safe_fee_msg, "channel": "WEB_PASTE"},
        )
        assert res_safe.status_code == 200
        assert res_safe.json()["data"]["verdict"] == "LIKELY_GENUINE"
        assert res_safe.json()["data"]["suspicious_phrases"] == []


def test_phase2_partially_verified_needs_review_and_21_scheme_aliases(seeded_env):
    client, _ = seeded_env

    # 1. NEEDS_REVIEW income threshold (₹2.5 lakh) must stay UNVERIFIED -> UNKNOWN_NEEDS_REVIEW
    res_income = client.post(
        "/api/v1/verify",
        json={
            "message": (
                "AP Post-Matric Scholarship annual family income limit is ₹2.5 lakh on https://jnanabhumi.ap.gov.in/"
            ),
            "channel": "WHATSAPP",
        },
    )
    assert res_income.status_code == 200
    d_inc = res_income.json()["data"]
    assert d_inc["verdict"] == "UNKNOWN_NEEDS_REVIEW"
    assert any(
        c["claim_type"] == "eligibility_threshold" and c["status"] == "UNVERIFIED"
        for c in d_inc["claim_checks"]
    )

    # 2. PARTIALLY_VERIFIED AP scheme payout claim must stay UNVERIFIED -> UNKNOWN_NEEDS_REVIEW
    res_ann = client.post(
        "/api/v1/verify",
        json={
            "message": (
                "AP Annadata Sukhibhava gives ₹20,000 per year to AP farmers via https://annadatasukhibhava.ap.gov.in/"
            ),
            "channel": "TELEGRAM",
        },
    )
    assert res_ann.status_code == 200
    d_ann = res_ann.json()["data"]
    assert d_ann["verdict"] == "UNKNOWN_NEEDS_REVIEW"
    assert any(c["status"] == "UNVERIFIED" for c in d_ann["claim_checks"])

    # 3. Last-verified metadata surfaced cleanly in indicator + 21-scheme alias & boundary precision
    res_sva = client.post(
        "/api/v1/verify",
        json={
            "message": "Street vendors can check PM SVANidhi micro-credit tranches on https://pmsvanidhi.mohua.gov.in/",
            "channel": "WEB_PASTE",
        },
    )
    assert res_sva.status_code == 200
    d_sva = res_sva.json()["data"]
    assert d_sva["verdict"] == "LIKELY_GENUINE"
    assert [s["slug"] for s in d_sva["matched_schemes"]] == ["pm-svanidhi"]
    assert any(
        ind["code"] == "scheme_matched" and "verified 2026-12-" in ind["detail"]
        for ind in d_sva["indicators"]
    )

    # Word "happy" must never match acronym "apy"
    res_happy = client.post(
        "/api/v1/verify",
        json={
            "message": "Stay happy and check local community camp updates tomorrow morning.",
            "channel": "WHATSAPP",
        },
    )
    assert res_happy.status_code == 200
    assert res_happy.json()["data"]["matched_schemes"] == []
    assert res_happy.json()["data"]["verdict"] == "UNKNOWN_NEEDS_REVIEW"


def test_phase3_normalizer_url_slash_spacing_and_punctuation(seeded_env):
    from app.verification import normalize_for_analysis
    from app.verification.url_analyzer import extract_urls

    # 1. Valid trailing-slash URL followed by prose must NOT swallow the next word.
    prose_msg = "Check https://pmkisan.gov.in/ without charging fees."
    norm_prose = normalize_for_analysis(prose_msg)
    assert "https://pmkisan.gov.in/ without" in norm_prose
    assert extract_urls(norm_prose) == ["https://pmkisan.gov.in/"]

    # 2. OCR-spaced URL with space before slash repairs cleanly.
    ocr_msg = "Apply at http : // pmkisan-bonus . xyz / apply now"
    norm_ocr = normalize_for_analysis(ocr_msg)
    assert "http://pmkisan-bonus.xyz/apply" in norm_ocr
    assert "http://pmkisan-bonus.xyz/apply" in extract_urls(norm_ocr)

    # 3. Trailing punctuation around URL is stripped cleanly without breaking prose.
    punct_msg = "Official portal (https://pmkisan.gov.in/), verify today."
    norm_punct = normalize_for_analysis(punct_msg)
    assert extract_urls(norm_punct) == ["https://pmkisan.gov.in/"]


def test_phase3_risk_scoring_confidence_and_breakdown(seeded_env):
    client, _ = seeded_env

    # Genuine verified message -> low risk, HIGH confidence, explicit non-probability note.
    res_gen = client.post(
        "/api/v1/verify",
        json={
            "message": (
                "PM-KISAN provides ₹6,000 per year in three installments of ₹2,000 via DBT. "
                "Verify status at https://pmkisan.gov.in/"
            ),
            "channel": "WEB_PASTE",
        },
    )
    assert res_gen.status_code == 200
    dg = res_gen.json()["data"]
    assert dg["verdict"] == "LIKELY_GENUINE"
    assert 0 <= dg["risk_score"] <= 15
    assert dg["confidence_level"] == "HIGH"
    assert dg["risk_breakdown"]["total_risk"] == dg["risk_score"]
    assert "NOT a statistical probability" in dg["risk_breakdown"]["note"]

    # Confirmed scam message -> high risk (>= 70), HIGH confidence.
    res_fake = client.post(
        "/api/v1/verify",
        json={
            "message": (
                "Pay ₹199 registration fee via UPI and send OTP to http://pmkisan-bonus.xyz/apply"
            ),
            "channel": "WHATSAPP",
        },
    )
    assert res_fake.status_code == 200
    df = res_fake.json()["data"]
    assert df["verdict"] == "LIKELY_FAKE"
    assert df["risk_score"] >= 70
    assert df["confidence_level"] == "HIGH"
    assert df["risk_breakdown"]["url_risk"] > 0
    assert df["risk_breakdown"]["phrase_risk"] > 0

    # Misleading message -> moderate risk (35-69), claim/phrase risk populated.
    res_mis = client.post(
        "/api/v1/verify",
        json={
            "message": "PM-KISAN now gives ₹15,000 per year to farmer families! https://pmkisan.gov.in/",
            "channel": "WHATSAPP",
        },
    )
    assert res_mis.status_code == 200
    dm = res_mis.json()["data"]
    assert dm["verdict"] == "MISLEADING"
    assert 35 <= dm["risk_score"] <= 69
    assert dm["risk_breakdown"]["claim_risk"] > 0

    # Insufficient evidence / URL-less mention -> UNKNOWN_NEEDS_REVIEW, LOW confidence.
    res_unk = client.post(
        "/api/v1/verify",
        json={
            "message": "PM-KISAN provides ₹6,000 per year to eligible farmer families.",
            "channel": "WHATSAPP",
        },
    )
    assert res_unk.status_code == 200
    du = res_unk.json()["data"]
    assert du["verdict"] == "UNKNOWN_NEEDS_REVIEW"
    assert du["confidence_level"] == "LOW"
    assert du["risk_score"] >= 10


def test_phase3_highlight_spans_invariants_and_pii_redaction(seeded_env):
    client, _ = seeded_env

    msg = (
        "PM-KISAN bonus: Pay ₹199 registration fee via UPI, send your OTP 482913, "
        "Aadhaar 123456789012, or call agent +91 98765 43210 on WhatsApp: http://pmkisan-bonus.xyz/apply"
    )
    res = client.post("/api/v1/verify", json={"message": msg, "channel": "WHATSAPP"})
    assert res.status_code == 200
    data = res.json()["data"]
    assert data["verdict"] == "LIKELY_FAKE"
    assert data["span_reference"] == "redacted_normalized_text"

    analyzed = data["analyzed_text"]
    for secret in ("482913", "123456789012", "98765", "43210"):
        assert secret not in analyzed
        for term in data["highlighted_terms"]:
            assert secret not in term
        for phrase in data["suspicious_phrases"]:
            assert secret not in phrase["matched_phrase"]
            assert secret not in phrase["snippet"]
        for span in data["highlight_spans"]:
            assert secret not in span["text"]

    assert len(data["highlight_spans"]) >= 2
    prev_end = -1
    for span in data["highlight_spans"]:
        assert 0 <= span["start"] < span["end"] <= len(analyzed)
        assert analyzed[span["start"] : span["end"]] == span["text"]
        assert span["start"] >= prev_end
        prev_end = span["end"]


def test_phase3_hindi_verification_advisories_and_devanagari_classifier(seeded_env):
    from app.verification.classifier import extract_lexical_tokens

    client, _ = seeded_env

    # 1. Invalid language rejected cleanly (422)
    res_bad_lang = client.post(
        "/api/v1/verify",
        json={"message": "PM-KISAN official portal https://pmkisan.gov.in/", "language": "fr"},
    )
    assert res_bad_lang.status_code == 422

    # 2. Genuine Hindi PM-KISAN notice -> LIKELY_GENUINE with Hindi summary/actions/disclaimer
    res_hi_gen = client.post(
        "/api/v1/verify",
        json={
            "message": (
                "पीएम किसान योजना के तहत पात्र किसान परिवारों को ₹6,000 प्रति वर्ष मिलते हैं। "
                "आधिकारिक पोर्टल: https://pmkisan.gov.in/"
            ),
            "channel": "WHATSAPP",
            "language": "hi",
        },
    )
    assert res_hi_gen.status_code == 200
    d_gen = res_hi_gen.json()["data"]
    assert d_gen["verdict"] == "LIKELY_GENUINE"
    assert d_gen["language"] == "hi"
    assert "आधिकारिक" in d_gen["summary"]
    assert "पोर्टल" in d_gen["disclaimer"]
    assert [s["slug"] for s in d_gen["matched_schemes"]] == ["pm-kisan"]

    # 3. Hindi scam message -> LIKELY_FAKE with Hindi summary and highlight spans
    res_hi_scam = client.post(
        "/api/v1/verify",
        json={
            "message": (
                "पीएम किसान के लिए ₹199 पंजीकरण शुल्क भरें और अपना ओटीपी 654321 भेजें: "
                "http://pmkisan-bonus.xyz/apply"
            ),
            "channel": "WHATSAPP",
            "language": "hi",
        },
    )
    assert res_hi_scam.status_code == 200
    d_scam = res_hi_scam.json()["data"]
    assert d_scam["verdict"] == "LIKELY_FAKE"
    assert "चेतावनी" in d_scam["summary"]
    assert "654321" not in d_scam["analyzed_text"]
    assert len(d_scam["highlight_spans"]) >= 2

    # 4. Hindi cyber-safety advisory with official URL -> LIKELY_GENUINE, zero phrase alerts
    res_hi_adv = client.post(
        "/api/v1/verify",
        json={
            "message": (
                "आधिकारिक सूचना: पीएम किसान में पंजीकरण शुल्क न भरें और अपना ओटीपी किसी को न बताएं। "
                "केवल https://pmkisan.gov.in/ पर जांच करें।"
            ),
            "channel": "WHATSAPP",
            "language": "hi",
        },
    )
    assert res_hi_adv.status_code == 200
    d_adv = res_hi_adv.json()["data"]
    assert d_adv["verdict"] == "LIKELY_GENUINE"
    assert d_adv["suspicious_phrases"] == []

    # 5. URL-less Hindi cyber-safety advisory -> UNKNOWN_NEEDS_REVIEW (not LIKELY_FAKE)
    res_hi_adv_no_url = client.post(
        "/api/v1/verify",
        json={
            "message": (
                "साइबर सुरक्षा चेतावनी: सरकारी योजना के नाम पर कभी भी पंजीकरण शुल्क न भरें और ओटीपी साझा न करें। "
                "हेल्पलाइन 1930 पर रिपोर्ट करें।"
            ),
            "channel": "WHATSAPP",
            "language": "hi",
        },
    )
    assert res_hi_adv_no_url.status_code == 200
    assert res_hi_adv_no_url.json()["data"]["verdict"] == "UNKNOWN_NEEDS_REVIEW"

    # 6. Devanagari tokenization keeps words intact across matras & filters Hindi stopwords
    lex_tokens, readable = extract_lexical_tokens("पीएम किसान योजना के लिए पंजीकरण और ओटीपी भेजें")
    assert "किसान" in lex_tokens
    assert "पंजीकरण" in lex_tokens
    assert "ओटीपी" in lex_tokens
    assert "योजना" in lex_tokens
    assert "के" not in readable
    assert "और" not in readable
