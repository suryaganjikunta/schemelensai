"""Phase 4 automated tests for v3.0.0 dataset integrity, group splitters, bootstrap CIs, and robustness."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings
from app.core.database import get_db
from app.db.seed import seed_database
from app.main import create_app
from app.models import Base
from app.verification.classifier import SchemeLinearClassifier
from app.verification.dataset import (
    _normalize_text_for_uniqueness,
    find_cross_split_group_overlaps,
    find_cross_split_near_duplicates,
    find_template_overlaps,
    group_stratified_k_fold_splits,
    group_stratified_train_val_test_split,
    load_labeled_dataset,
    load_v3_dataset,
    load_v3_independent_test_dataset,
    stratified_train_test_split,
)
from app.verification.v3_evaluator import (
    compute_bootstrap_ci,
    compute_v2_dataset_audit,
    run_robustness_audit,
)


def _seeded_app():
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def _fk_on(dbapi_conn, _record):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    with factory() as s:
        seed_database(s)
    app = create_app(Settings(_env_file=None))

    def _override_db():
        with factory() as session:
            yield session

    app.dependency_overrides[get_db] = _override_db
    return engine, factory, app


def test_v3_and_independent_datasets_schema_diversity_and_zero_v2_test_overlap():
    v2 = load_labeled_dataset()
    _, v2_test = stratified_train_test_split(v2.records, test_ratio=0.2, seed=42)
    v2_test_texts = {_normalize_text_for_uniqueness(r.text) for r in v2_test}

    v3 = load_v3_dataset()
    indep = load_v3_independent_test_dataset()

    assert len(v3.records) >= 1500
    assert len(indep.records) == 240
    assert v3.label_counts() == {"LIKELY_FAKE": 520, "LIKELY_GENUINE": 520, "MISLEADING": 520}
    assert indep.label_counts() == {"LIKELY_FAKE": 80, "LIKELY_GENUINE": 80, "MISLEADING": 80}

    assert {r.language for r in v3.records} == {"en", "te", "hi", "te-en", "hi-en"}
    assert {r.language for r in indep.records} == {"en", "te", "hi", "te-en", "hi-en"}
    assert all(r.category and r.campaign_group for r in v3.records)
    assert all(r.category and r.campaign_group for r in indep.records)
    assert any(r.scheme_slug is None for r in v3.records)
    assert any(r.scheme_slug is None for r in indep.records)

    v3_norms = {_normalize_text_for_uniqueness(r.text) for r in v3.records}
    indep_norms = {_normalize_text_for_uniqueness(r.text) for r in indep.records}
    assert v3_norms.isdisjoint(v2_test_texts)
    assert indep_norms.isdisjoint(v2_test_texts)
    assert v3_norms.isdisjoint(indep_norms)
    assert find_cross_split_group_overlaps(v3.records, indep.records) == []
    assert find_template_overlaps(v3.records, indep.records) == []
    assert find_cross_split_near_duplicates(v3.records, indep.records, threshold=0.80) == []


def test_group_aware_splitters_prevent_campaign_and_template_leakage():
    v3 = load_v3_dataset()
    tr1, va1, te1 = group_stratified_train_val_test_split(v3.records, val_ratio=0.15, test_ratio=0.15, seed=42)
    tr2, va2, te2 = group_stratified_train_val_test_split(v3.records, val_ratio=0.15, test_ratio=0.15, seed=42)
    assert [r.id for r in tr1] == [r.id for r in tr2]
    assert [r.id for r in va1] == [r.id for r in va2]
    assert [r.id for r in te1] == [r.id for r in te2]
    assert len(tr1) + len(va1) + len(te1) == len(v3.records)
    assert find_cross_split_group_overlaps(tr1, te1) == []
    assert find_cross_split_group_overlaps(tr1, va1) == []
    assert find_cross_split_group_overlaps(va1, te1) == []
    assert find_template_overlaps(tr1, te1) == []
    assert find_cross_split_near_duplicates(tr1, te1, threshold=0.80) == []

    folds = group_stratified_k_fold_splits(tr1, k=5, seed=42)
    assert len(folds) == 5
    for f_tr, f_va in folds:
        assert find_cross_split_group_overlaps(f_tr, f_va) == []


def test_bootstrap_ci_and_v2_dataset_audit_invariants():
    v2 = load_labeled_dataset()
    audit = compute_v2_dataset_audit(v2, seed=42)
    assert audit["total_records"] == 420
    assert audit["synthetic_percentage"] == pytest.approx(79.05, abs=0.1)
    assert audit["unscoped_missing_scheme_count"] == 0
    assert audit["url_presence_pct_by_label"]["LIKELY_GENUINE"] == 100.0

    sample = (
        [r for r in v2.records if r.label == "LIKELY_GENUINE"][:10]
        + [r for r in v2.records if r.label == "MISLEADING"][:10]
        + [r for r in v2.records if r.label == "LIKELY_FAKE"][:10]
    )
    preds = [r.label for r in sample]
    ci_a = compute_bootstrap_ci(sample, preds, n_bootstrap=200, seed=42)
    ci_b = compute_bootstrap_ci(sample, preds, n_bootstrap=200, seed=42)
    assert ci_a == ci_b
    assert ci_a["accuracy_ci"] == [1.0, 1.0]
    assert ci_a["macro_f1_ci"] == [1.0, 1.0]


def test_robustness_audit_and_harmless_wording_invariance():
    engine, factory, _ = _seeded_app()
    try:
        v3 = load_v3_dataset()
        tr, _, _ = group_stratified_train_val_test_split(v3.records, val_ratio=0.15, test_ratio=0.15, seed=42)
        clf = SchemeLinearClassifier(epochs=20, calibrate_temperature=False).fit(tr)
        with factory() as session:
            audit = run_robustness_audit(session, clf)
        assert audit["total_cases"] >= 15
        assert audit["invariance_consistency_rate"] == 1.0
        assert audit["false_positives_genuine"] == 0
        assert audit["false_negatives_fake"] == 0
    finally:
        engine.dispose()


def test_evaluation_endpoint_exposes_preserved_v2_and_v3_benchmark():
    engine, _, app = _seeded_app()
    try:
        client = TestClient(app)
        res = client.get("/api/v1/verify/evaluation")
        assert res.status_code == 200
        assert res.headers["cache-control"] == "no-store"
        data = res.json()["data"]
        assert data["total_records"] == 420
        assert "r2_hybrid" in data["models"]
        v3 = data["v3_benchmark"]
        assert v3["total_records"] >= 1500
        assert v3["independent_records"] == 240
        assert v3["leakage_checks"]["group_overlap_train_test"] == 0
        assert v3["leakage_checks"]["group_overlap_v3_independent"] == 0
        assert v3["leakage_checks"]["overlap_with_v2_held_out_test"] == 0
        assert "bootstrap_ci_95" in v3["independent_test"]["models"]["r2_hybrid"]
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def test_model_to_production_preprocessing_and_metadata_consistency():
    engine, _, app = _seeded_app()
    try:
        client = TestClient(app)

        # 1. OCR-spaced phishing is caught identically by live API (normalized before R1 + ML)
        ocr_msg = "OCR: AP NTR Bharosa pension blocked. Install h t t p : / / sspensions-ap . top / update . apk and enter P I N 1234"
        ocr_res = client.post(
            "/api/v1/verify",
            json={"message": ocr_msg, "channel": "OCR_TEXT", "language": "en"},
        )
        assert ocr_res.status_code == 200
        assert ocr_res.json()["data"]["verdict"] == "LIKELY_FAKE"

        # 2. URL-less genuine notice never becomes LIKELY_GENUINE in live API even if standalone ML predicts genuine
        nourl_msg = "PM-KISAN provides Rs. 6,000 per year in three installments of Rs. 2,000 via DBT for eligible farmer families."
        nourl_res = client.post(
            "/api/v1/verify",
            json={"message": nourl_msg, "channel": "WHATSAPP", "language": "en"},
        )
        assert nourl_res.status_code == 200
        nourl_data = nourl_res.json()["data"]
        assert nourl_data["verdict"] == "UNKNOWN_NEEDS_REVIEW"
        assert nourl_data["classifier_assessment"]["predicted_label"] == "LIKELY_GENUINE"

        # 3. Evaluation endpoint transparently reports live production runtime metadata
        eval_res = client.get("/api/v1/verify/evaluation")
        assert eval_res.status_code == 200
        meta = eval_res.json()["data"]["production_runtime_metadata"]
        assert meta["active_classifier_class"] == "SchemeLinearClassifier"
        assert meta["standalone_nb_deployed"] is False
        assert "336" in meta["active_training_split"]
    finally:
        app.dependency_overrides.clear()
        engine.dispose()
