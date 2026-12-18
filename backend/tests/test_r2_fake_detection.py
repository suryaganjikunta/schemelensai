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
    assert len(dataset.records) >= 200
    assert len(dataset.records) == 240

    labels = dataset.label_counts()
    assert labels == {
        "LIKELY_FAKE": 80,
        "LIKELY_GENUINE": 80,
        "MISLEADING": 80,
    }

    provenance = dataset.provenance_counts()
    assert provenance["VERIFIED_OFFICIAL_EXCERPT"] >= 20
    assert provenance["SYNTHETIC_ADVERSARIAL"] >= 150
    assert sum(provenance.values()) == len(dataset.records)

    for rec in dataset.records:
        if rec.provenance == "VERIFIED_OFFICIAL_EXCERPT":
            assert "synthetic" not in rec.source_reference.casefold()
        else:
            assert "synthetic" in rec.source_reference.casefold()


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

    assert len(train_a) == 192
    assert len(test_a) == 48

    train_ids = {r.id for r in train_a}
    test_ids = {r.id for r in test_a}
    assert train_ids.isdisjoint(test_ids)
    assert len(train_ids | test_ids) == 240

    # 16 held-out examples per class
    for lbl in ("LIKELY_GENUINE", "MISLEADING", "LIKELY_FAKE"):
        assert sum(1 for r in test_a if r.label == lbl) == 16
        assert sum(1 for r in train_a if r.label == lbl) == 64


def test_classifier_unfitted_guard_and_predictions():
    clf = SchemeMessageClassifier()
    with pytest.raises(RuntimeError):
        clf.predict("PM-KISAN test message")

    default_clf = get_default_classifier()
    assert default_clf.train_size == 192

    fake_pred = default_clf.predict(
        "Pay ₹199 registration fee via UPI and send your OTP to http://pmkisan-bonus.xyz/apply"
    )
    assert fake_pred.predicted_label == "LIKELY_FAKE"
    assert abs(sum(fake_pred.probabilities.values()) - 1.0) < 0.01
    assert len(fake_pred.top_risk_terms) > 0


def test_evaluator_metrics_and_confusion_matrix_consistency():
    summary = run_r2_evaluation()
    assert summary.total_records == 240
    assert summary.train_count == 192
    assert summary.test_count == 48

    for suite in (summary.r1_rules_only, summary.r2_classifier_only, summary.r2_hybrid):
        assert suite.total_evaluated == 48
        assert 0.0 <= suite.accuracy <= 1.0
        assert 0.0 <= suite.macro_precision <= 1.0
        assert 0.0 <= suite.macro_recall <= 1.0
        assert 0.0 <= suite.macro_f1 <= 1.0
        assert suite.avg_latency_ms < 5000.0

        total_cm = sum(
            sum(row.values()) for row in suite.confusion_matrix.values()
        )
        assert total_cm == 48
        for lbl, metrics in suite.per_class.items():
            assert metrics.support == 16
            assert metrics.tp == suite.confusion_matrix[lbl][lbl]

    # Target F1 >= 0.85 on held-out test set for trained R2 classifier and hybrid pipeline
    assert summary.r2_classifier_only.macro_f1 >= 0.85
    assert summary.r2_hybrid.macro_f1 >= 0.85

    report_md = render_evaluation_report(summary)
    assert "VERIFIED_OFFICIAL_EXCERPT" in report_md
    assert "SYNTHETIC_ADVERSARIAL" in report_md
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
    assert data["classifier_assessment"]["train_sample_count"] == 192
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
