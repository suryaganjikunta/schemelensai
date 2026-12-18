"""Comprehensive automated tests for R3 Eligibility Assistant catalog, benchmark, and API."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings
from app.core.database import get_db
from app.db.seed import CATEGORIES_FILE, load_seed_payloads, seed_database
from app.eligibility import EligibilityEngine, EligibilityOutcome
from app.eligibility.benchmark import (
    load_citizen_test_profiles,
    render_r3_evaluation_report,
    run_r3_eligibility_benchmark,
)
from app.main import create_app
from app.models import Base, ReviewStatus, VerificationStatus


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


def test_r3_catalog_has_21_schemes_and_preserves_verification_boundaries():
    categories, schemes = load_seed_payloads()
    assert len(categories) == 8
    assert len(schemes) >= 20
    assert len(schemes) == 21

    for scheme in schemes:
        assert scheme.official_url is not None and scheme.official_url.startswith("https://")
        assert scheme.last_verified_at is not None
        assert scheme.benefit_summary is not None and scheme.benefit_summary.en
        assert len(scheme.required_documents) >= 1
        assert len(scheme.eligibility_rules) >= 1

        if scheme.verification_status == VerificationStatus.PARTIALLY_VERIFIED:
            assert any(r.review_status == ReviewStatus.NEEDS_REVIEW for r in scheme.eligibility_rules)

            # A PARTIALLY_VERIFIED scheme must never return a definitive ELIGIBLE outcome.
            engine = EligibilityEngine()
            res = engine.evaluate(
                scheme,
                {
                    "fields": {
                        "domicile_state": "AP",
                        "is_adult_woman": True,
                        "age": 30,
                        "household_has_existing_lpg_connection": False,
                        "has_active_domestic_lpg_connection": True,
                    }
                },
            )
            assert res.outcome != EligibilityOutcome.ELIGIBLE


def test_load_seed_payloads_rejects_duplicate_scheme_slugs(tmp_path: Path):
    single = {
        "slug": "dup-scheme",
        "category_slug": "agriculture",
        "government_level": "CENTRAL",
        "state_code": None,
        "department": {"en": "Ministry"},
        "name": {"en": "Dup Scheme"},
        "short_description": {"en": "Test scheme"},
        "sources": [
            {
                "source_key": "src-1",
                "title": "Portal",
                "url": "https://example.gov.in/",
                "authority": "GoI",
                "document_type": "PORTAL",
                "accessed_at": "2026-12-18",
            }
        ],
    }
    f1 = tmp_path / "one.json"
    f2 = tmp_path / "two.json"
    f1.write_text(json.dumps(single), encoding="utf-8")
    f2.write_text(json.dumps([single]), encoding="utf-8")

    with pytest.raises(ValueError, match="Duplicate scheme slug"):
        load_seed_payloads(CATEGORIES_FILE, (f1, f2))


def test_r3_citizen_benchmark_meets_accuracy_and_covers_all_five_outcomes():
    suite = load_citizen_test_profiles()
    assert len(suite.profiles) >= 20
    assert len(suite.profiles) == 26
    assert all(p.provenance == "SYNTHETIC_CITIZEN_PROFILE" for p in suite.profiles)

    summary = run_r3_eligibility_benchmark()
    assert summary.total_profiles == 26
    assert summary.accuracy >= 0.90
    assert summary.passed_profiles == 26
    assert set(summary.outcome_distribution.keys()) == {
        "ELIGIBLE",
        "POTENTIALLY_ELIGIBLE",
        "NOT_ELIGIBLE",
        "INSUFFICIENT_INFORMATION",
        "MANUAL_REVIEW",
    }

    total_cm = sum(sum(row.values()) for row in summary.confusion_matrix.values())
    assert total_cm == summary.total_profiles

    report = render_r3_evaluation_report(summary)
    assert "SYNTHETIC_CITIZEN_PROFILE" in report
    assert "NEEDS_REVIEW" in report


def test_eligibility_api_returns_verified_date_benefits_docs_and_protects_pii(seeded_env):
    client, _ = seeded_env

    res_pmjdy = client.post(
        "/api/v1/schemes/pmjdy/eligibility",
        json={
            "fields": {
                "is_indian_resident": True,
                "age": 27,
                "has_valid_kyc_document": True,
            },
            "language": "te",
        },
    )
    assert res_pmjdy.status_code == 200
    assert res_pmjdy.headers["cache-control"] == "no-store"

    data = res_pmjdy.json()["data"]
    assert data["outcome"] == "ELIGIBLE"
    assert data["is_definitive"] is True
    assert data["last_verified_at"] is not None
    assert data["official_url"] == "https://pmjdy.gov.in/"
    assert data["benefit_summary"]["en"]
    assert data["benefit_summary"]["te"]
    assert len(data["required_documents"]) == 2
    assert len(data["sources"]) == 2
    assert all("applicant_value" not in r for r in data["rule_results"])

    # AP state scheme returns PARTIALLY_VERIFIED POTENTIALLY_ELIGIBLE + explicit NEEDS_REVIEW rules
    res_ap = client.post(
        "/api/v1/schemes/ap-deepam-2-free-lpg/eligibility",
        json={
            "fields": {
                "domicile_state": "AP",
                "has_active_domestic_lpg_connection": True,
            },
            "language": "en",
        },
    )
    assert res_ap.status_code == 200
    ap_data = res_ap.json()["data"]
    assert ap_data["outcome"] == "POTENTIALLY_ELIGIBLE"
    assert ap_data["is_definitive"] is False
    assert ap_data["scheme_verification_status"] == "PARTIALLY_VERIFIED"
    assert ap_data["unverified_rules_count"] == 1
    assert len(ap_data["required_documents"]) == 2
