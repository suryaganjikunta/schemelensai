"""Comprehensive tests for R3 eligibility evaluation, AND/OR rules, boundaries, alternatives, and recommendations."""

from __future__ import annotations

from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings
from app.core.database import get_db
from app.db.seed import seed_database
from app.eligibility import (
    ApplicantData,
    ApplicantValidationError,
    EligibilityEngine,
    EligibilityOutcome,
    LoadedRule,
    LoadedScheme,
    SourceReference,
)
from app.eligibility.r3_evaluation import R3_EVALUATION_PROFILES, run_r3_evaluation
from app.main import create_app
from app.models import Base, GovernmentLevel, ReviewStatus, VerificationStatus


def _build_r3_client():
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

    app_settings = Settings(_env_file=None, verify_rate_limit=120)
    app = create_app(app_settings)

    def _override_db():
        with factory() as session:
            yield session

    app.dependency_overrides[get_db] = _override_db
    return engine, TestClient(app)


def _sample_source() -> SourceReference:
    return SourceReference(
        source_key="official-test",
        title="Official Test Guideline",
        url="https://example.gov.in/guidelines",
        authority="Government Test Department",
        document_type="GUIDELINES",
        accessed_at=date(2026, 12, 19),
    )


def test_r3_evaluation_suite_meets_90_percent_target():
    assert len(R3_EVALUATION_PROFILES) >= 20
    report = run_r3_evaluation()
    assert report["meets_target"] is True
    assert report["rule_engine_accuracy"] >= 0.90
    assert report["failed_profiles"] == 0


def test_compound_all_of_and_any_of_rules_and_plain_custom_manual_review():
    src = _sample_source()
    engine = EligibilityEngine()

    and_scheme = LoadedScheme(
        slug="test-and-scheme",
        name={"en": "Test AND Scheme"},
        government_level=GovernmentLevel.CENTRAL,
        verification_status=VerificationStatus.VERIFIED,
        sources=[src],
        eligibility_rules=[
            LoadedRule(
                rule_key="and-income-age",
                field_name="income_and_age",
                operator="CUSTOM",
                rule_value={
                    "all_of": [
                        {"field_name": "age", "operator": "GTE", "rule_value": {"years": 18}},
                        {
                            "field_name": "annual_family_income_inr",
                            "operator": "LTE",
                            "rule_value": {"amount_inr": 250000},
                        },
                    ]
                },
                description={"en": "Applicant must be >= 18 AND annual income <= ₹2,50,000."},
                is_mandatory=True,
                is_exclusion=False,
                review_status=ReviewStatus.VERIFIED,
                source=src,
            )
        ],
    )
    assert (
        engine.evaluate(and_scheme, {"fields": {"age": 22, "annual_family_income_inr": 200000}}).outcome
        == EligibilityOutcome.ELIGIBLE
    )
    assert (
        engine.evaluate(and_scheme, {"fields": {"age": 17, "annual_family_income_inr": 100000}}).outcome
        == EligibilityOutcome.NOT_ELIGIBLE
    )
    missing_res = engine.evaluate(and_scheme, {"fields": {"age": 22}})
    assert missing_res.outcome == EligibilityOutcome.INSUFFICIENT_INFORMATION
    assert "annual_family_income_inr" in missing_res.missing_fields

    or_scheme = LoadedScheme(
        slug="test-or-scheme",
        name={"en": "Test OR Scheme"},
        government_level=GovernmentLevel.CENTRAL,
        verification_status=VerificationStatus.VERIFIED,
        sources=[src],
        eligibility_rules=[
            LoadedRule(
                rule_key="or-category",
                field_name="priority_group",
                operator="CUSTOM",
                rule_value={
                    "any_of": [
                        {"field_name": "is_farmer", "operator": "EQ", "rule_value": {"required": True}},
                        {"field_name": "is_artisan", "operator": "EQ", "rule_value": {"required": True}},
                    ]
                },
                description={"en": "Must be a farmer OR an artisan."},
                is_mandatory=True,
                is_exclusion=False,
                review_status=ReviewStatus.VERIFIED,
                source=src,
            )
        ],
    )
    # Short-circuit OR passes even if second branch is missing
    assert engine.evaluate(or_scheme, {"fields": {"is_farmer": True}}).outcome == EligibilityOutcome.ELIGIBLE
    assert (
        engine.evaluate(or_scheme, {"fields": {"is_farmer": False, "is_artisan": False}}).outcome
        == EligibilityOutcome.NOT_ELIGIBLE
    )
    assert (
        engine.evaluate(or_scheme, {"fields": {"is_farmer": False}}).outcome
        == EligibilityOutcome.INSUFFICIENT_INFORMATION
    )

    plain_custom = LoadedScheme(
        slug="test-plain-custom",
        name={"en": "Plain Custom"},
        government_level=GovernmentLevel.CENTRAL,
        verification_status=VerificationStatus.VERIFIED,
        sources=[src],
        eligibility_rules=[
            LoadedRule(
                rule_key="manual-only",
                field_name="land_shape",
                operator="CUSTOM",
                rule_value={"note": "requires manual committee review"},
                description={"en": "Committee review rule."},
                is_mandatory=True,
                is_exclusion=False,
                review_status=ReviewStatus.VERIFIED,
                source=src,
            )
        ],
    )
    assert (
        engine.evaluate(plain_custom, {"fields": {"land_shape": "irregular"}}).outcome
        == EligibilityOutcome.MANUAL_REVIEW
    )


def test_invalid_inputs_conflicts_and_alternative_schemes_via_api():
    engine, client = _build_r3_client()
    try:
        # Invalid negative age raises ApplicantValidationError in engine / 422 in API
        with pytest.raises(ApplicantValidationError):
            EligibilityEngine().evaluate(
                LoadedScheme(
                    slug="dummy",
                    name={"en": "Dummy"},
                    government_level=GovernmentLevel.CENTRAL,
                    verification_status=VerificationStatus.VERIFIED,
                    sources=[_sample_source()],
                    eligibility_rules=[],
                ),
                ApplicantData(fields={"age": -5}),
            )

        bad_req = client.post(
            "/api/v1/schemes/pmjjby/eligibility",
            json={"fields": {"age": -5}, "language": "en"},
        )
        assert bad_req.status_code == 422

        # Wrong type for age -> MANUAL_REVIEW (INVALID_DATA)
        wrong_type = client.post(
            "/api/v1/schemes/pmjjby/eligibility",
            json={"fields": {"age": "thirty"}, "language": "en"},
        )
        assert wrong_type.status_code == 200
        assert wrong_type.json()["data"]["outcome"] == "MANUAL_REVIEW"

        # Ineligible PMJJBY (age=65) returns NOT_ELIGIBLE + deterministic alternative schemes (e.g. PMSBY / SCSS)
        inelig = client.post(
            "/api/v1/schemes/pmjjby/eligibility",
            json={
                "fields": {
                    "age": 65,
                    "is_indian_resident": True,
                    "is_nri_or_huf": False,
                    "has_savings_bank_or_post_office_account": True,
                    "aadhaar_linked_bank_account": True,
                    "consent_for_auto_debit": True,
                },
                "language": "en",
            },
        )
        assert inelig.status_code == 200
        data = inelig.json()["data"]
        assert data["outcome"] == "NOT_ELIGIBLE"
        assert data["application_process"] is not None
        alt_slugs = {item["slug"] for item in data["alternative_schemes"]}
        assert len(alt_slugs) >= 1
        assert "pmjjby" not in alt_slugs
        assert alt_slugs & {"pmsby", "senior-citizen-savings-scheme"}

        # Conflicting income-tax flags -> MANUAL_REVIEW
        conflict_res = client.post(
            "/api/v1/schemes/atal-pension-yojana/eligibility",
            json={
                "fields": {
                    "is_indian_citizen": True,
                    "age": 30,
                    "has_savings_bank_or_post_office_account": True,
                    "is_income_tax_payer": True,
                    "paid_income_tax_last_ay": False,
                },
                "language": "en",
            },
        )
        assert conflict_res.status_code == 200
        assert conflict_res.json()["data"]["outcome"] == "MANUAL_REVIEW"
        assert len(conflict_res.json()["data"]["conflicts"]) >= 1

        # Scheme detail exposes source-backed application_process & application_url
        detail = client.get("/api/v1/schemes/pm-kisan")
        assert detail.status_code == 200
        d = detail.json()["data"]
        assert d["application_process"]["en"]
        assert d["application_url"] == "https://pmkisan.gov.in/"
    finally:
        client.app.dependency_overrides.clear()
        engine.dispose()


def test_expanded_recommendations_and_profile_conflicts():
    engine, client = _build_r3_client()
    try:
        res = client.post(
            "/api/v1/schemes/recommend",
            json={
                "age": 20,
                "state_code": "AP",
                "district": "Guntur",
                "occupation": "student",
                "is_student": False,
                "education_level": "undergraduate",
                "caste_category": "BC",
                "annual_income_inr": 150000,
                "has_disability": False,
                "housing_type": "rented",
                "is_rural": True,
                "language": "te",
            },
        )
        assert res.status_code == 200
        data = res.json()["data"]
        assert data["total_evaluated"] == 21
        assert len(data["profile_conflicts"]) == 1
        assert isinstance(data["excluded_schemes"], list)
        first = data["recommendations"][0]
        assert "passed_rules_count" in first
        assert "failed_rules_count" in first
        assert "missing_rules_count" in first
        assert first["application_process"] is not None
    finally:
        client.app.dependency_overrides.clear()
        engine.dispose()
