"""Comprehensive automated tests for R2 fake detection, dataset, evaluation, and API."""

from __future__ import annotations

import urllib.request

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings
from app.core.database import get_db
from app.db.seed import seed_database
from app.main import create_app
from app.models import Base
from app.verification import (
    MessageChannel,
    SchemeMessageClassifier,
    VerificationVerdict,
    get_default_classifier,
    load_labeled_dataset,
    stratified_train_test_split,
    verify_forwarded_message,
)
from app.verification.dataset import DatasetRecord
from app.verification.evaluator import render_evaluation_report, run_r2_evaluation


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


def test_labeled_dataset_size_uniqueness_and_provenance():
    dataset = load_labeled_dataset()
    assert len(dataset.records) >= 400
    assert len(dataset.records) == 420

    labels = dataset.label_counts()
    assert labels == {
        "LIKELY_FAKE": 140,
        "LIKELY_GENUINE": 140,
        "MISLEADING": 140,
    }

    provenance = dataset.provenance_counts()
    assert provenance["VERIFIED_OFFICIAL_EXCERPT"] >= 60
    assert provenance["MANUALLY_AUTHORED"] >= 15
    assert provenance["SYNTHETIC_ADVERSARIAL"] >= 300
    assert sum(provenance.values()) == len(dataset.records)

    languages = {r.language for r in dataset.records}
    assert languages == {"en", "te", "hi"}
    schemes_covered = {r.scheme_slug for r in dataset.records if r.scheme_slug}
    assert len(schemes_covered) == 21

    for rec in dataset.records:
        ref = rec.source_reference.casefold()
        if rec.provenance == "VERIFIED_OFFICIAL_EXCERPT":
            assert "synthetic" not in ref
        elif rec.provenance == "MANUALLY_AUTHORED":
            assert "synthetic" not in ref
            assert "manual" in ref or "authored" in ref
        else:
            assert "synthetic" in ref or "adversarial" in ref


def test_dataset_record_rejects_misleading_provenance():
    with pytest.raises(ValidationError):
        DatasetRecord(
            id="BAD-001",
            text="Synthetic scam claiming ₹100 fee via UPI for PM-KISAN.",
            label="LIKELY_FAKE",
            provenance="VERIFIED_OFFICIAL_EXCERPT",
            source_reference="Synthetic scam sample",
            labeling_criteria="Contains UPI fee scam pattern.",
        )

    with pytest.raises(ValidationError):
        DatasetRecord(
            id="BAD-002",
            text="Real-looking claim pretending synthetic data is an official URL.",
            label="LIKELY_FAKE",
            provenance="SYNTHETIC_ADVERSARIAL",
            source_reference="https://pmkisan.gov.in/",
            labeling_criteria="Tests provenance guard.",
        )


def test_stratified_split_is_deterministic_and_disjoint():
    dataset = load_labeled_dataset()
    train_a, test_a = stratified_train_test_split(dataset.records, test_ratio=0.2, seed=42)
    train_b, test_b = stratified_train_test_split(dataset.records, test_ratio=0.2, seed=42)

    assert [r.id for r in train_a] == [r.id for r in train_b]
    assert [r.id for r in test_a] == [r.id for r in test_b]

    assert len(train_a) == 336
    assert len(test_a) == 84

    train_ids = {r.id for r in train_a}
    test_ids = {r.id for r in test_a}
    assert train_ids.isdisjoint(test_ids)
    assert len(train_ids | test_ids) == 420

    # 28 held-out examples per class
    for lbl in ("LIKELY_GENUINE", "MISLEADING", "LIKELY_FAKE"):
        assert sum(1 for r in test_a if r.label == lbl) == 28
        assert sum(1 for r in train_a if r.label == lbl) == 112


def test_classifier_unfitted_guard_and_predictions():
    clf = SchemeMessageClassifier()
    with pytest.raises(RuntimeError):
        clf.predict("PM-KISAN test message")

    default_clf = get_default_classifier()
    assert default_clf.train_size == 336

    fake_pred = default_clf.predict(
        "Pay ₹199 registration fee via UPI and send your OTP to http://pmkisan-bonus.xyz/apply"
    )
    assert fake_pred.predicted_label == "LIKELY_FAKE"
    assert abs(sum(fake_pred.probabilities.values()) - 1.0) < 0.01
    assert len(fake_pred.top_risk_terms) > 0


def test_evaluator_metrics_and_confusion_matrix_consistency():
    summary = run_r2_evaluation()
    assert summary.total_records == 420
    assert summary.train_count == 336
    assert summary.test_count == 84
    assert summary.schemes_covered_count == 21

    for suite in (
        summary.r1_rules_only,
        summary.r2_lexical_only,
        summary.r2_classifier_only,
        summary.r2_hybrid,
    ):
        assert suite.total_evaluated == 84
        assert 0.0 <= suite.accuracy <= 1.0
        assert 0.0 <= suite.macro_precision <= 1.0
        assert 0.0 <= suite.macro_recall <= 1.0
        assert 0.0 <= suite.macro_f1 <= 1.0
        assert suite.avg_latency_ms < 5000.0

        total_cm = sum(
            sum(row.values()) for row in suite.confusion_matrix.values()
        )
        assert total_cm == 84
        for lbl, metrics in suite.per_class.items():
            assert metrics.support == 28
            assert metrics.tp == suite.confusion_matrix[lbl][lbl]

    # Target F1 >= 0.85 on held-out test set for lexical, hybrid-feature NB, and full hybrid pipeline
    assert summary.r2_lexical_only.macro_f1 >= 0.85
    assert summary.r2_classifier_only.macro_f1 >= 0.85
    assert summary.r2_hybrid.macro_f1 >= 0.85
    assert summary.cross_validation.k_folds == 5
    assert summary.cross_validation.lexical_only.mean_macro_f1 >= 0.85
    assert summary.cross_validation.hybrid_feature.mean_macro_f1 >= 0.85

    report_md = render_evaluation_report(summary)
    assert "VERIFIED_OFFICIAL_EXCERPT" in report_md
    assert "MANUALLY_AUTHORED" in report_md
    assert "SYNTHETIC_ADVERSARIAL" in report_md
    assert "5-Fold Cross-Validation" in report_md
    assert "Confusion Matrix" in report_md


@pytest.mark.parametrize(
    "message,expected_verdict,expected_code",
    [
        (
            "Contact private PM-KISAN agent on WhatsApp and send your Aadhaar card photo 123456789012 and bank passbook copy.",
            "LIKELY_FAKE",
            "whatsapp_agent_pii_request",
        ),
        (
            "పీఎం కిసాన్ లిస్ట్‌లో పేరు చేర్చడానికి మా వాట్సాప్ నంబర్‌కు మీ ఆధార్ ఫోటో మరియు బ్యాంకు పాస్‌బుక్ కాపీ పంపండి.",
            "LIKELY_FAKE",
            "whatsapp_agent_pii_request",
        ),
        (
            "PM-KISAN self-declaration letter overrides income tax payer exclusion so taxpayers can still claim ₹6,000.",
            "MISLEADING",
            "false_exclusion_override",
        ),
        (
            "Official PM-KISAN lookalike form: https://pmkisan-gov-in.support-verify.com/update",
            "LIKELY_FAKE",
            None,
        ),
    ],
)
def test_api_verify_r2_highlighted_terms_and_classifier_assessment(
    seeded_env,
    message: str,
    expected_verdict: str,
    expected_code: str | None,
):
    client, _ = seeded_env
    res = client.post(
        "/api/v1/verify",
        json={"message": message, "channel": "WHATSAPP", "language": "en"},
    )
    assert res.status_code == 200
    assert res.headers["cache-control"] == "no-store"

    data = res.json()["data"]
    assert data["verdict"] == expected_verdict
    assert len(data["highlighted_terms"]) >= 1
    assert data["classifier_assessment"] is not None
    assert data["classifier_assessment"]["train_sample_count"] == 336
    assert abs(sum(data["classifier_assessment"]["probabilities"].values()) - 1.0) < 0.01

    if expected_code:
        assert expected_code in {p["code"] for p in data["suspicious_phrases"]}
    # Sensitive 12-digit sequences must never leak into highlighted_terms or phrase snippets.
    for term in data["highlighted_terms"]:
        assert "123456789012" not in term


def test_api_verify_genuine_has_no_highlighted_risk_terms_and_stays_offline(monkeypatch, seeded_env):
    def _fail_urlopen(*_args, **_kwargs):
        raise AssertionError("R2 verification must remain strictly offline")

    monkeypatch.setattr(urllib.request, "urlopen", _fail_urlopen)
    client, factory = seeded_env

    res_gen = client.post(
        "/api/v1/verify",
        json={
            "message": (
                "PM-KISAN provides ₹6,000 per year in three ₹2,000 installments via DBT. "
                "Verify status at https://pmkisan.gov.in/"
            ),
            "channel": "WEB_PASTE",
            "language": "en",
        },
    )
    assert res_gen.status_code == 200
    gen_data = res_gen.json()["data"]
    assert gen_data["verdict"] == "LIKELY_GENUINE"
    assert gen_data["highlighted_terms"] == []
    assert gen_data["classifier_assessment"]["predicted_label"] == "LIKELY_GENUINE"

    # Reusable stateless service call for OCR / Telegram bot pipelines remains fast & offline
    with factory() as session:
        direct = verify_forwarded_message(
            session,
            "Local village notice for PM Kusum solar pump subsidy check tomorrow morning.",
            channel=MessageChannel.OCR_TEXT,
            language="en",
        )
        assert direct.verdict == VerificationVerdict.UNKNOWN_NEEDS_REVIEW
        assert direct.highlighted_terms == ()


def test_dataset_near_duplicates_and_language_label_balance():
    from app.verification.dataset import find_near_duplicates

    dataset = load_labeled_dataset()
    lang_matrix = dataset.language_label_counts()
    assert set(lang_matrix.keys()) == {"en", "te", "hi"}
    for lang, counts in lang_matrix.items():
        assert sum(counts.values()) > 0
        assert set(counts.keys()).issubset({"LIKELY_GENUINE", "MISLEADING", "LIKELY_FAKE"})
    scheme_matrix = dataset.scheme_label_counts()
    assert len(scheme_matrix) >= 21

    # Smoke-check duplicate detector catches a synthetic near-duplicate pair cleanly.
    pair = [
        DatasetRecord(
            id="ND-001",
            text="Pay ₹199 processing fee via UPI for PM-KISAN update at http://pmkisan-bonus.xyz/pay",
            label="LIKELY_FAKE",
            provenance="SYNTHETIC_ADVERSARIAL",
            source_reference="Synthetic adversarial duplicate test",
            labeling_criteria="UPI fee scam with fake domain.",
        ),
        DatasetRecord(
            id="ND-002",
            text="Pay ₹199 processing fee via UPI for PM-KISAN update at http://pmkisan-bonus.xyz/pay!",
            label="LIKELY_FAKE",
            provenance="SYNTHETIC_ADVERSARIAL",
            source_reference="Synthetic adversarial duplicate test",
            labeling_criteria="UPI fee scam with fake domain.",
        ),
    ]
    found = find_near_duplicates(pair, threshold=0.92)
    assert len(found) == 1
    assert found[0][0] == "ND-001" and found[0][1] == "ND-002"


@pytest.mark.parametrize(
    "url,expected_status",
    [
        ("https://pmkisan.gov.in.claim-portal.com/login", "SUSPICIOUS_DOMAIN"),
        ("https://pmk1san.gov.in.claim-check.xyz/update", "SUSPICIOUS_DOMAIN"),
        ("https://xn--pmkisan-gov-9za.com/apply", "SUSPICIOUS_DOMAIN"),
        ("https://evil-redirect.xyz/?next=https://pmkisan.gov.in/", "SUSPICIOUS_DOMAIN"),
        ("http://pmkisan-claim.com:8443/pay", "SUSPICIOUS_DOMAIN"),
        ("https://bit.ly/pmkisan-2026", "URL_SHORTENER"),
        ("https://example.com/downloads/pmkisan.apk", "SUSPICIOUS_DOMAIN"),
    ],
)
def test_adversarial_lookalike_url_detection_matrix(seeded_env, url: str, expected_status: str):
    client, _ = seeded_env
    res = client.post(
        "/api/v1/verify",
        json={
            "message": f"PM-KISAN scheme status check link: {url}",
            "channel": "WHATSAPP",
            "language": "en",
        },
    )
    assert res.status_code == 200
    data = res.json()["data"]
    assert len(data["suspicious_urls"]) >= 1
    assert data["suspicious_urls"][0]["status"] == expected_status
    assert data["verdict"] in {"LIKELY_FAKE", "MISLEADING"}


def test_r2_multilingual_four_verdict_matrix(seeded_env):
    client, _ = seeded_env
    cases = [
        # English
        (
            "en",
            "Under PM-KISAN, eligible farmer families receive ₹6,000 per year in three installments of ₹2,000 via DBT. Official portal: https://pmkisan.gov.in/",
            "LIKELY_GENUINE",
        ),
        (
            "en",
            "URGENT PM-KISAN bonus! Pay ₹199 fee via UPI and share OTP 445566 at http://pmkisan-bonus.xyz/pay",
            "LIKELY_FAKE",
        ),
        (
            "en",
            "PM-KISAN beneficiaries will now receive ₹15,000 per year directly in their bank account.",
            "MISLEADING",
        ),
        (
            "en",
            "Local community welfare support forms will be discussed next Monday morning.",
            "UNKNOWN_NEEDS_REVIEW",
        ),
        # Telugu
        (
            "te",
            "పీఎం కిసాన్ అర్హత కలిగిన రైతు కుటుంబాలకు సంవత్సరానికి రూ. 6,000 మూడు వాయిదాలలో అందుతుంది. https://pmkisan.gov.in/",
            "LIKELY_GENUINE",
        ),
        (
            "te",
            "పీఎం కిసాన్ ₹6,000 కోసం వెంటనే ₹199 ఫీజు UPI పంపండి OTP చెప్పండి http://pmkisan-bonus.xyz/",
            "LIKELY_FAKE",
        ),
        (
            "te",
            "పీఎం కిసాన్ కింద రైతులకు ఇకపై సంవత్సరానికి రూ. 18,000 జమ అవుతుంది!",
            "MISLEADING",
        ),
        (
            "te",
            "మా గ్రామంలో వచ్చే వారం కొత్త స్థానిక సహాయ కార్యక్రమం సమావేశం జరుగుతుంది.",
            "UNKNOWN_NEEDS_REVIEW",
        ),
        # Hindi
        (
            "hi",
            "पीएम-किसान योजना के अंतर्गत प्रति वर्ष ₹6,000 मिलते हैं। आधिकारिक पोर्टल: https://pmkisan.gov.in/",
            "LIKELY_GENUINE",
        ),
        (
            "hi",
            "तत्काल! पीएम-किसान बोनस ₹6,000 पाने के लिए ₹199 फीस UPI से भेजें और OTP दें http://pmkisan-bonus.xyz/",
            "LIKELY_FAKE",
        ),
        (
            "hi",
            "पीएम-किसान योजना में अब हर साल ₹18,000 सीधे खाते में जमा किए जाएंगे।",
            "MISLEADING",
        ),
        (
            "hi",
            "स्थानीय समुदाय में अगले सप्ताह नए कल्याण कार्यक्रम पर चर्चा होगी।",
            "UNKNOWN_NEEDS_REVIEW",
        ),
    ]
    for lang, msg, expected in cases:
        res = client.post(
            "/api/v1/verify",
            json={"message": msg, "channel": "WHATSAPP", "language": lang},
        )
        assert res.status_code == 200, (lang, msg, res.text)
        data = res.json()["data"]
        assert data["language"] == lang
        assert data["verdict"] == expected, (lang, msg, data["verdict"])


def test_r2_zero_train_test_duplicate_and_template_leakage():
    from app.verification.dataset import (
        _normalize_text_for_uniqueness,
        find_cross_split_near_duplicates,
        find_near_duplicates,
        find_template_overlaps,
    )

    dataset = load_labeled_dataset()
    train, test = stratified_train_test_split(dataset.records, test_ratio=0.2, seed=42)

    assert len(find_near_duplicates(dataset.records, threshold=0.80)) == 0
    assert len(find_cross_split_near_duplicates(train, test, threshold=0.80)) == 0
    assert len(find_template_overlaps(train, test)) == 0
    assert {r.id for r in train}.isdisjoint({r.id for r in test})
    assert {_normalize_text_for_uniqueness(r.text) for r in train}.isdisjoint(
        {_normalize_text_for_uniqueness(r.text) for r in test}
    )

    # Smoke-check: template overlap detector catches URL/currency-swapped clones across splits.
    tr_sample = [
        DatasetRecord(
            id="TMP-001",
            text="Pay ₹199 fee for PM-KISAN update at http://pmkisan-a.xyz/pay",
            label="LIKELY_FAKE",
            provenance="SYNTHETIC_ADVERSARIAL",
            source_reference="Synthetic adversarial template test",
            labeling_criteria="Fee scam template.",
        )
    ]
    te_sample = [
        DatasetRecord(
            id="TMP-002",
            text="Pay ₹499 fee for PM-KISAN update at http://pmkisan-b.xyz/claim",
            label="LIKELY_FAKE",
            provenance="SYNTHETIC_ADVERSARIAL",
            source_reference="Synthetic adversarial template test",
            labeling_criteria="Fee scam template variant.",
        )
    ]
    overlaps = find_template_overlaps(tr_sample, te_sample)
    assert len(overlaps) == 1
    assert overlaps[0][0] == "TMP-001" and overlaps[0][1] == "TMP-002"


@pytest.mark.parametrize(
    "msg,expect_spans",
    [
        ("PM-KISAN bonus! Share your OTP 445566 immediately to confirm deposit.", True),
        ("Pay ₹250 processing fee via UPI to activate PM-KISAN payment.", True),
        ("Check PM-KISAN status at https://pmkisan.gov.in.claim-portal.com/login", True),
        ("Shortened link for PM-KISAN update: https://bit.ly/pmkisan-2026", True),
        (
            "PM-KISAN provides ₹6,000 per year in three ₹2,000 installments via DBT. Official site: https://pmkisan.gov.in/",
            False,
        ),
    ],
)
def test_r2_suspicious_phrase_and_url_highlight_spans(seeded_env, msg: str, expect_spans: bool):
    client, _ = seeded_env
    res = client.post(
        "/api/v1/verify",
        json={"message": msg, "channel": "WHATSAPP", "language": "en"},
    )
    assert res.status_code == 200
    data = res.json()["data"]
    analyzed = data["analyzed_text"]
    spans = data["highlight_spans"]
    if expect_spans:
        assert len(spans) >= 1
        for span in spans:
            assert 0 <= span["start"] < span["end"] <= len(analyzed)
            assert analyzed[span["start"] : span["end"]] == span["text"]
            assert "445566" not in span["text"]
    else:
        assert data["verdict"] == "LIKELY_GENUINE"
        assert spans == []


def test_api_verify_evaluation_endpoint_serves_real_json_and_503_when_missing(seeded_env, monkeypatch):
    client, _ = seeded_env
    ok_res = client.get("/api/v1/verify/evaluation")
    assert ok_res.status_code == 200
    assert ok_res.headers["cache-control"] == "no-store"
    data = ok_res.json()["data"]
    assert data["total_records"] == 420
    assert data["train_count"] == 336
    assert data["test_count"] == 84
    assert data["leakage_checks"]["cross_split_template_overlap_count"] == 0
    hybrid = data["models"]["r2_hybrid"]
    assert 0.0 <= hybrid["fake_precision"] <= 1.0
    assert 0.0 <= hybrid["fake_recall"] <= 1.0
    cm_total = sum(sum(row.values()) for row in hybrid["confusion_matrix"].values())
    assert cm_total == 84

    monkeypatch.setattr("app.api.routes.verify.load_saved_evaluation_metrics", lambda: None)
    missing_res = client.get("/api/v1/verify/evaluation")
    assert missing_res.status_code == 503


def test_r1_intelligence_regression_fixes(seeded_env):
    """Regression coverage for bugs identified in the strictly train-only error audit."""
    client, _ = seeded_env

    # 1. Telugu PMJJBY genuine message: ₹2,00,000 life cover must NOT be misclassified as a premium.
    te_pmjjby = client.post(
        "/api/v1/verify",
        json={
            "message": "PMJJBY సంవత్సరానికి రూ. 436 ప్రీమియంతో రూ. 2,00,000 జీవిత బీమా కవర్ అందిస్తుంది. వివరాలు: https://jansuraksha.gov.in/",
            "channel": "WHATSAPP",
            "language": "te",
        },
    )
    assert te_pmjjby.status_code == 200
    assert te_pmjjby.json()["data"]["verdict"] == "LIKELY_GENUINE"
    assert not any(c["status"] == "CONTRADICTED" for c in te_pmjjby.json()["data"]["claim_checks"])

    # 2. Hindi anti-scam advisory using "जरूरत नहीं है".
    hi_advisory = client.post(
        "/api/v1/verify",
        json={
            "message": "सतर्कता संदेश: पीएम उज्ज्वला योजना में APK डाउनलोड करने या QR कोड स्कैन करके पैसा भेजने की जरूरत नहीं है। आधिकारिक वेबसाइट https://www.pmuy.gov.in/ है।",
            "channel": "WHATSAPP",
            "language": "hi",
        },
    )
    assert hi_advisory.status_code == 200
    assert hi_advisory.json()["data"]["verdict"] == "LIKELY_GENUINE"

    # 3. Hinglish & Tenglish anti-scam advisories.
    hinglish_adv = client.post(
        "/api/v1/verify",
        json={
            "message": "Hinglish advisory: PM-KISAN status check karne ke liye kisi ko OTP mat share karo aur koi registration fee mat bhejo. Sirf https://pmkisan.gov.in/ par check karein.",
            "channel": "WHATSAPP",
            "language": "en",
        },
    )
    assert hinglish_adv.status_code == 200
    assert hinglish_adv.json()["data"]["verdict"] == "LIKELY_GENUINE"

    tenglish_adv = client.post(
        "/api/v1/verify",
        json={
            "message": "Tenglish alert: PM-KISAN kosam OTP share cheyakandi, registration fee pay cheyakandi. Official link https://pmkisan.gov.in/ lo check cheyandi.",
            "channel": "WHATSAPP",
            "language": "te",
        },
    )
    assert tenglish_adv.status_code == 200
    assert tenglish_adv.json()["data"]["verdict"] == "LIKELY_GENUINE"

    # 4. Hindi phishing with "CVV और OTP डालें" and spoofed "-gov.com" SSY domain.
    hi_phish = client.post(
        "/api/v1/verify",
        json={
            "message": "सुकन्या समृद्धि बोनस ₹50,000! तुरंत http://ssy-bonus-gov.com/claim पर CVV और OTP डालें।",
            "channel": "WHATSAPP",
            "language": "hi",
        },
    )
    assert hi_phish.status_code == 200
    hi_phish_data = hi_phish.json()["data"]
    assert hi_phish_data["verdict"] == "LIKELY_FAKE"
    assert any(u["status"] == "SUSPICIOUS_DOMAIN" for u in hi_phish_data["suspicious_urls"])
    assert any(p["code"] == "credential_or_otp_harvest" for p in hi_phish_data["suspicious_phrases"])

    # 5. Blog rumor -> MISLEADING (not over-escalated to LIKELY_FAKE); Google Form -> LIKELY_FAKE.
    blog_rumor = client.post(
        "/api/v1/verify",
        json={
            "message": "Read PM-KISAN latest installment news update on https://welfare-news.blogspot.com/2026/update",
            "channel": "WHATSAPP",
            "language": "en",
        },
    )
    assert blog_rumor.status_code == 200
    blog_data = blog_rumor.json()["data"]
    assert blog_data["verdict"] == "MISLEADING"
    assert blog_data["suspicious_urls"][0]["status"] == "UNVERIFIED_EXTERNAL"

    form_phish = client.post(
        "/api/v1/verify",
        json={
            "message": "Submit your PM-KISAN KYC update on https://forms.gle/pmkisanfakeform today.",
            "channel": "WHATSAPP",
            "language": "en",
        },
    )
    assert form_phish.status_code == 200
    assert form_phish.json()["data"]["verdict"] == "LIKELY_FAKE"

    # 6. Shortener + urgency only -> MISLEADING; shortener + UPI fee -> LIKELY_FAKE.
    short_urg = client.post(
        "/api/v1/verify",
        json={
            "message": "PM-KISAN 20000 rupees bonus last date is today! Check at https://bit.ly/pmk-claim",
            "channel": "WHATSAPP",
            "language": "en",
        },
    )
    assert short_urg.status_code == 200
    assert short_urg.json()["data"]["verdict"] == "MISLEADING"

    short_fee = client.post(
        "/api/v1/verify",
        json={
            "message": "PM-KISAN update: pay ₹199 registration fee via UPI at https://bit.ly/pmk-fee",
            "channel": "WHATSAPP",
            "language": "en",
        },
    )
    assert short_fee.status_code == 200
    assert short_fee.json()["data"]["verdict"] == "LIKELY_FAKE"

    # 7. Subtle impersonation on WhatsApp.
    impersonation = client.post(
        "/api/v1/verify",
        json={
            "message": "Government approval officer on WhatsApp says you must complete verification to unlock subsidy.",
            "channel": "WHATSAPP",
            "language": "en",
        },
    )
    assert impersonation.status_code == 200
    assert impersonation.json()["data"]["verdict"] == "LIKELY_FAKE"


def test_evidence_breakdown_and_linear_classifier_calibration(seeded_env):
    from app.verification.classifier import SchemeLinearClassifier, compute_calibration_metrics
    from app.verification.dataset import load_labeled_dataset, stratified_train_test_split

    client, _ = seeded_env
    res = client.post(
        "/api/v1/verify",
        json={
            "message": "New National Solar Rooftop Relief 2026 announcement circulating on WhatsApp.",
            "channel": "WHATSAPP",
            "language": "en",
        },
    )
    assert res.status_code == 200
    data = res.json()["data"]
    assert data["verdict"] == "UNKNOWN_NEEDS_REVIEW"
    ev = data["evidence_breakdown"]
    assert ev is not None
    assert len(ev["detected_evidence"]) >= 1
    assert len(ev["inferred_risk"]) >= 1
    assert len(ev["missing_evidence"]) >= 1
    assert len(ev["uncertainty_notes"]) >= 1
    assert "probability" in ev["score_interpretation"].lower()
    assert data["classifier_assessment"]["calibration_note"] != ""

    ds = load_labeled_dataset()
    train_records, test_records = stratified_train_test_split(ds.records, test_ratio=0.2, seed=42)
    clf = SchemeLinearClassifier(epochs=20, calibrate_temperature=True).fit(train_records)
    assert clf.temperature > 0
    probs_list = []
    for rec in test_records[:15]:
        pred = clf.predict(rec.text)
        assert abs(sum(pred.probabilities.values()) - 1.0) <= 0.01
        assert pred.calibration_note != ""
        probs_list.append(pred.probabilities)
    brier, ece = compute_calibration_metrics([r.label for r in test_records[:15]], probs_list)
    assert 0.0 <= brier <= 2.0
    assert 0.0 <= ece <= 1.0
