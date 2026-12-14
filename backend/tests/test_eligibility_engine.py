from datetime import date

import pytest
from pydantic import ValidationError
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from app.db.seed import seed_database
from app.eligibility import (
    ApplicantData,
    ApplicantValidationError,
    EligibilityEngine,
    EligibilityOutcome,
    InvalidSchemeConfigError,
    LoadedRule,
    LoadedScheme,
    RuleEvaluationStatus,
    SourceReference,
    evaluate_eligibility,
    load_scheme_from_orm,
)
from app.models import (
    Base,
    EligibilityRule,
    GovernmentLevel,
    ReviewStatus,
    RuleOperator,
    Scheme,
    SchemeCategory,
    SchemeSource,
    VerificationStatus,
)
from app.schemas.seed import SchemeSeed


@pytest.fixture
def seeded_session():
    engine = create_engine("sqlite+pysqlite:///:memory:")

    @event.listens_for(engine, "connect")
    def _enable_sqlite_fks(dbapi_conn, _record):
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    with factory() as session:
        seed_database(session)
        yield session
    engine.dispose()


def _source(key: str = "official-doc") -> SourceReference:
    return SourceReference(
        source_key=key,
        title="Official Government Guidelines",
        url="https://pmkisan.gov.in/",
        authority="Government of India",
        document_type="GUIDELINES",
        accessed_at=date(2026, 12, 14),
    )


def _rule(
    rule_key: str,
    field_name: str,
    operator: str,
    rule_value: dict,
    *,
    is_mandatory: bool = True,
    is_exclusion: bool = False,
    review_status: ReviewStatus = ReviewStatus.VERIFIED,
    source_excerpt: str = "Official guideline text.",
    source: SourceReference | None = None,
) -> LoadedRule:
    return LoadedRule(
        rule_key=rule_key,
        field_name=field_name,
        operator=operator,
        rule_value=rule_value,
        description={"en": f"Rule {rule_key}", "te": f"నియమం {rule_key}"},
        is_mandatory=is_mandatory,
        is_exclusion=is_exclusion,
        review_status=review_status,
        source_excerpt=source_excerpt,
        source=source or _source(),
    )


def _pm_kisan_eligible_fields() -> dict:
    return {
        "landholding_farmer_family": True,
        "aadhaar_ekyc_completed": True,
        "aadhaar_seeded_bank_account": True,
        "is_institutional_landholder": False,
        "holds_constitutional_or_elected_post": False,
        "is_government_or_psu_employee": False,
        "monthly_pension_inr": 0,
        "paid_income_tax_last_ay": False,
        "is_registered_practicing_professional": False,
        "is_nri": False,
    }


# 1. Eligible applicant
def test_eligible_applicant_pm_kisan(seeded_session: Session):
    engine = EligibilityEngine()
    result = engine.evaluate_from_session(
        seeded_session,
        "pm-kisan",
        ApplicantData(fields=_pm_kisan_eligible_fields()),
    )
    assert result.outcome == EligibilityOutcome.ELIGIBLE
    assert result.is_definitive is True
    assert result.verified_rules_count == 10
    assert result.unverified_rules_count == 0
    assert result.missing_fields == []
    assert result.conflicts == []
    assert all(r.status == RuleEvaluationStatus.PASSED for r in result.rule_results)
    assert "does not constitute official government approval" in result.disclaimer
    assert len(result.sources) == 3


# 2. Ineligible applicant + split PM-KISAN Aadhaar bank seeding check
def test_ineligible_applicant_pm_kisan_inclusion_and_exclusions(seeded_session: Session):
    engine = EligibilityEngine()

    # Fails inclusion (not a landholding farmer family)
    fields = _pm_kisan_eligible_fields()
    fields["landholding_farmer_family"] = False
    res_inclusion = engine.evaluate_from_session(seeded_session, "pm-kisan", {"fields": fields})
    assert res_inclusion.outcome == EligibilityOutcome.NOT_ELIGIBLE
    assert res_inclusion.is_definitive is True
    failed = [r for r in res_inclusion.rule_results if r.status == RuleEvaluationStatus.FAILED]
    assert [r.rule_key for r in failed] == ["landholding-farmer-family"]

    # Fails Aadhaar-seeded bank account even when e-KYC is complete
    fields = _pm_kisan_eligible_fields()
    fields["aadhaar_seeded_bank_account"] = False
    res_bank = engine.evaluate_from_session(seeded_session, "pm-kisan", {"fields": fields})
    assert res_bank.outcome == EligibilityOutcome.NOT_ELIGIBLE
    assert res_bank.is_definitive is True
    failed_bank = [r for r in res_bank.rule_results if r.status == RuleEvaluationStatus.FAILED]
    assert [r.rule_key for r in failed_bank] == ["aadhaar-seeded-bank-account"]

    # Triggers practicing professional exclusion
    fields = _pm_kisan_eligible_fields()
    fields["is_registered_practicing_professional"] = "Doctor"
    res_prof = engine.evaluate_from_session(seeded_session, "pm-kisan", {"fields": fields})
    assert res_prof.outcome == EligibilityOutcome.NOT_ELIGIBLE
    assert res_prof.is_definitive is True
    failed_prof = [r for r in res_prof.rule_results if r.status == RuleEvaluationStatus.FAILED]
    assert [r.rule_key for r in failed_prof] == ["exclude-registered-professionals"]

    # Fails verified AP domicile rule on AP Post-Matric Scholarship
    res_ap = engine.evaluate_from_session(
        seeded_session,
        "ap-post-matric-scholarship-rtf-mtf",
        {"fields": {"domicile_state": "TS"}},
    )
    assert res_ap.outcome == EligibilityOutcome.NOT_ELIGIBLE
    assert res_ap.is_definitive is True


# 3. Missing applicant information
def test_missing_applicant_information(seeded_session: Session):
    fields = _pm_kisan_eligible_fields()
    del fields["aadhaar_ekyc_completed"]
    del fields["aadhaar_seeded_bank_account"]
    del fields["monthly_pension_inr"]

    result = EligibilityEngine().evaluate_from_session(
        seeded_session,
        "pm-kisan",
        {"fields": fields},
    )
    assert result.outcome == EligibilityOutcome.INSUFFICIENT_INFORMATION
    assert result.is_definitive is False
    assert result.missing_fields == [
        "aadhaar_ekyc_completed",
        "aadhaar_seeded_bank_account",
        "monthly_pension_inr",
    ]


# 4. Invalid input (including recursive NaN/Inf, limits, and duplicate-error avoidance)
def test_invalid_applicant_domain_values_and_limits_raise_validation_error(seeded_session: Session):
    engine = EligibilityEngine()

    with pytest.raises(ApplicantValidationError, match="cannot be negative"):
        engine.evaluate_from_session(
            seeded_session,
            "pm-kisan",
            {"fields": {"monthly_pension_inr": -500}},
        )

    with pytest.raises(ApplicantValidationError, match="finite number"):
        engine.evaluate_from_session(
            seeded_session,
            "pm-kisan",
            {"fields": {"monthly_pension_inr": float("nan")}},
        )

    with pytest.raises(ApplicantValidationError, match="finite number"):
        engine.evaluate_from_session(
            seeded_session,
            "pm-kisan",
            {"fields": {"nested": {"items": [1, float("inf")]}}},
        )

    with pytest.raises(ApplicantValidationError) as exc_info:
        engine.evaluate_from_session(
            seeded_session,
            "pm-kisan",
            {"fields": {"attendance_percentage": -5}},
        )
    assert len(exc_info.value.errors) == 1
    assert "between 0 and 100" in exc_info.value.errors[0]

    with pytest.raises(ApplicantValidationError, match="maximum string length"):
        engine.evaluate_from_session(
            seeded_session,
            "pm-kisan",
            {"fields": {"note": "x" * 501}},
        )

    too_many = {f"field_{i}": i for i in range(101)}
    with pytest.raises(ApplicantValidationError, match="maximum field count"):
        engine.evaluate_from_session(
            seeded_session,
            "pm-kisan",
            {"fields": too_many},
        )


def test_wrong_field_type_yields_invalid_data_and_manual_review(seeded_session: Session):
    fields = _pm_kisan_eligible_fields()
    fields["monthly_pension_inr"] = True  # boolean must never be treated as numeric 1

    result = EligibilityEngine().evaluate_from_session(
        seeded_session,
        "pm-kisan",
        {"fields": fields},
    )
    assert result.outcome == EligibilityOutcome.MANUAL_REVIEW
    assert result.is_definitive is False
    pension_result = next(r for r in result.rule_results if r.rule_key == "exclude-high-pensioners")
    assert pension_result.status == RuleEvaluationStatus.INVALID_DATA


# 5. Conflicting information (scheme-relevant vs. unrelated conflicts)
def test_conflicting_information_routes_to_manual_review(seeded_session: Session):
    fields = _pm_kisan_eligible_fields()
    fields["is_pensioner"] = False
    fields["monthly_pension_inr"] = 5000

    result = EligibilityEngine().evaluate_from_session(
        seeded_session,
        "pm-kisan",
        {
            "fields": fields,
            "document_fields": {"paid_income_tax_last_ay": True},
        },
    )
    assert result.outcome == EligibilityOutcome.MANUAL_REVIEW
    assert result.is_definitive is False
    assert len(result.conflicts) == 2


def test_unrelated_conflict_does_not_block_scheme_and_remains_transparent(seeded_session: Session):
    fields = _pm_kisan_eligible_fields()
    fields["is_student"] = False
    fields["attendance_percentage"] = 85

    result = EligibilityEngine().evaluate_from_session(
        seeded_session,
        "pm-kisan",
        {"fields": fields},
    )
    assert result.outcome == EligibilityOutcome.ELIGIBLE
    assert result.is_definitive is True
    assert len(result.conflicts) == 1
    assert result.conflicts[0].fields == ["is_student", "attendance_percentage"]
    assert "unrelated to this scheme" in result.summary


# 6. Unverified rules and UNVERIFIED / OUTDATED schemes
def test_unverified_and_outdated_schemes_never_produce_definitive_result():
    src = _source()
    for status in (VerificationStatus.UNVERIFIED, VerificationStatus.OUTDATED):
        scheme = LoadedScheme(
            slug=f"scheme-{status.value.lower()}",
            name={"en": "Test Scheme"},
            government_level=GovernmentLevel.CENTRAL,
            verification_status=status,
            sources=[src],
            eligibility_rules=[
                _rule("r1", "age", "GTE", {"value": 18}, review_status=ReviewStatus.VERIFIED, source=src)
            ],
        )
        res_pass = evaluate_eligibility(scheme, {"fields": {"age": 25}})
        res_fail = evaluate_eligibility(scheme, {"fields": {"age": 10}})
        assert res_pass.outcome == EligibilityOutcome.MANUAL_REVIEW
        assert res_pass.is_definitive is False
        assert res_fail.outcome == EligibilityOutcome.MANUAL_REVIEW
        assert res_fail.is_definitive is False


def test_all_unverified_rules_on_verified_scheme_yields_manual_review():
    src = _source()
    scheme = LoadedScheme(
        slug="all-outdated-rules",
        name={"en": "Outdated Rules Scheme"},
        government_level=GovernmentLevel.CENTRAL,
        verification_status=VerificationStatus.PARTIALLY_VERIFIED,
        sources=[src],
        eligibility_rules=[
            _rule("r1", "age", "GTE", {"value": 18}, review_status=ReviewStatus.OUTDATED, source=src),
            _rule("r2", "income_inr", "LTE", {"amount_inr": 100000}, review_status=ReviewStatus.NEEDS_REVIEW, source=src),
        ],
    )
    res = evaluate_eligibility(scheme, {"fields": {"age": 30, "income_inr": 50000}})
    assert res.outcome == EligibilityOutcome.MANUAL_REVIEW
    assert res.is_definitive is False
    assert res.verified_rules_count == 0
    assert res.unverified_rules_count == 2
    assert all(r.status == RuleEvaluationStatus.UNVERIFIED_RULE for r in res.rule_results)


# 7. NEEDS_REVIEW rules (AP Post-Matric Scholarship preserved as seeded)
def test_ap_post_matric_scholarship_preserves_needs_review_and_returns_potentially_eligible(
    seeded_session: Session,
):
    result = EligibilityEngine().evaluate_from_session(
        seeded_session,
        "ap-post-matric-scholarship-rtf-mtf",
        {
            "fields": {
                "domicile_state": "AP",
                "annual_family_income_inr": 150000,
                "attendance_percentage": 85,
            }
        },
    )
    assert result.outcome == EligibilityOutcome.POTENTIALLY_ELIGIBLE
    assert result.is_definitive is False
    assert result.verified_rules_count == 1
    assert result.unverified_rules_count == 8
    assert result.required_fields == ["domicile_state"]

    by_key = {r.rule_key: r for r in result.rule_results}
    assert by_key["domicile-andhra-pradesh"].status == RuleEvaluationStatus.PASSED
    for key, rr in by_key.items():
        if key != "domicile-andhra-pradesh":
            assert rr.review_status == ReviewStatus.NEEDS_REVIEW
            assert rr.status == RuleEvaluationStatus.UNVERIFIED_RULE


# 8. Boundary conditions & verified vs self-declared exemptions
def test_pm_kisan_pension_boundary_and_exemption_verification(seeded_session: Session):
    engine = EligibilityEngine()

    # 9999.99 < 10000 -> ELIGIBLE
    below = _pm_kisan_eligible_fields()
    below["monthly_pension_inr"] = 9999.99
    assert engine.evaluate_from_session(seeded_session, "pm-kisan", {"fields": below}).outcome == EligibilityOutcome.ELIGIBLE

    # 10000 >= 10000 without exemption -> NOT_ELIGIBLE
    exact = _pm_kisan_eligible_fields()
    exact["monthly_pension_inr"] = 10000
    assert engine.evaluate_from_session(seeded_session, "pm-kisan", {"fields": exact}).outcome == EligibilityOutcome.NOT_ELIGIBLE

    # Self-declared exemption MUST NOT override into definitive ELIGIBLE -> MANUAL_REVIEW
    res_declared = engine.evaluate_from_session(
        seeded_session,
        "pm-kisan",
        {"fields": exact, "exemptions": ["MTS"]},
    )
    assert res_declared.outcome == EligibilityOutcome.MANUAL_REVIEW
    assert res_declared.is_definitive is False
    pension_rule = next(r for r in res_declared.rule_results if r.rule_key == "exclude-high-pensioners")
    assert pension_rule.status == RuleEvaluationStatus.MANUAL_REVIEW

    # Document-verified exemption allows ELIGIBLE
    res_verified = engine.evaluate_from_session(
        seeded_session,
        "pm-kisan",
        {"fields": exact, "verified_exemptions": ["MTS"]},
    )
    assert res_verified.outcome == EligibilityOutcome.ELIGIBLE
    assert res_verified.is_definitive is True

    # Verified exemption via document_fields also works
    res_doc_verified = engine.evaluate_from_session(
        seeded_session,
        "pm-kisan",
        {"fields": exact, "document_fields": {"employment_category": "Group D"}},
    )
    assert res_doc_verified.outcome == EligibilityOutcome.ELIGIBLE
    assert res_doc_verified.is_definitive is True


def test_operator_boundary_conditions_and_minor_edge_cases():
    src = _source()
    scheme = LoadedScheme(
        slug="boundary-operators",
        name={"en": "Boundary Operator Test"},
        government_level=GovernmentLevel.CENTRAL,
        verification_status=VerificationStatus.VERIFIED,
        sources=[src],
        eligibility_rules=[
            _rule("age-between", "age", "BETWEEN", {"min": 18, "max": 60, "inclusive": True}, source=src),
            _rule("income-lte", "income_inr", "LTE", {"amount_inr": 250000}, source=src),
            _rule("score-gt", "score", "GT", {"value": 50}, source=src),
            _rule("debt-lt", "debt_inr", "LT", {"value": 1000}, source=src),
            _rule("status-neq", "status", "NEQ", {"value": "BLACKLISTED"}, source=src),
            _rule("cat-in", "category", "IN", {"allowed": [True, "SC", "ST", "BC"]}, source=src),
            _rule("cat-not-in", "employment", "NOT_IN", {"values": ["REGULAR_GOVT"]}, source=src),
            _rule("doc-exists", "ration_card", "EXISTS", {}, source=src),
        ],
    )
    passing_fields = {
        "age": 18,
        "income_inr": 250000,
        "score": 51,
        "debt_inr": 999,
        "status": "ACTIVE",
        "category": "bc",
        "employment": "FARMER",
        "ration_card": "RC-123",
    }
    assert evaluate_eligibility(scheme, {"fields": passing_fields}).outcome == EligibilityOutcome.ELIGIBLE

    # Fail exact GT boundary (50 is not > 50)
    failing_fields = dict(passing_fields, score=50)
    assert evaluate_eligibility(scheme, {"fields": failing_fields}).outcome == EligibilityOutcome.NOT_ELIGIBLE

    # Bool must not match inside IN allowed list when string expected
    bool_cat_fields = dict(passing_fields, category=True)
    res_bool = evaluate_eligibility(scheme, {"fields": bool_cat_fields})
    assert res_bool.outcome == EligibilityOutcome.MANUAL_REVIEW


# 9. Optional rules, empty collections, and compound rule_value rejection
def test_optional_only_all_failed_never_returns_eligible():
    src = _source()
    scheme = LoadedScheme(
        slug="optional-only",
        name={"en": "Optional Only"},
        government_level=GovernmentLevel.CENTRAL,
        verification_status=VerificationStatus.VERIFIED,
        sources=[src],
        eligibility_rules=[
            _rule("o1", "has_skill_cert", "EQ", {"required": True}, is_mandatory=False, source=src),
        ],
    )
    res = evaluate_eligibility(scheme, {"fields": {"has_skill_cert": False}})
    assert res.outcome == EligibilityOutcome.MANUAL_REVIEW
    assert res.is_definitive is False


def test_mandatory_pass_with_optional_fail_or_missing_summaries():
    src = _source()
    scheme = LoadedScheme(
        slug="mand-plus-opt",
        name={"en": "Mandatory Plus Optional"},
        government_level=GovernmentLevel.CENTRAL,
        verification_status=VerificationStatus.VERIFIED,
        sources=[src],
        eligibility_rules=[
            _rule("m1", "is_citizen", "EQ", {"required": True}, is_mandatory=True, source=src),
            _rule("o1", "has_skill_cert", "EQ", {"required": True}, is_mandatory=False, source=src),
        ],
    )
    res_opt_fail = evaluate_eligibility(scheme, {"fields": {"is_citizen": True, "has_skill_cert": False}})
    assert res_opt_fail.outcome == EligibilityOutcome.ELIGIBLE
    assert "optional rule(s) were not met" in res_opt_fail.summary
    assert "satisfies all 2" not in res_opt_fail.summary

    res_opt_miss = evaluate_eligibility(scheme, {"fields": {"is_citizen": True}})
    assert res_opt_miss.outcome == EligibilityOutcome.POTENTIALLY_ELIGIBLE
    assert "optional verified rule(s) could not be evaluated" in res_opt_miss.summary
    assert "0 rule(s) remain unverified" not in res_opt_miss.summary


def test_empty_collections_return_insufficient_information():
    src = _source()
    not_in_scheme = LoadedScheme(
        slug="notin-empty",
        name={"en": "NotIn Empty"},
        government_level=GovernmentLevel.CENTRAL,
        verification_status=VerificationStatus.VERIFIED,
        sources=[src],
        eligibility_rules=[
            _rule("n1", "employment", "NOT_IN", {"values": ["GOVT"]}, source=src),
        ],
    )
    for bad_empty in ([], [""]):
        res = evaluate_eligibility(not_in_scheme, {"fields": {"employment": bad_empty}})
        assert res.outcome == EligibilityOutcome.INSUFFICIENT_INFORMATION
        assert res.rule_results[0].status == RuleEvaluationStatus.MISSING_DATA

    exists_scheme = LoadedScheme(
        slug="exists-empty",
        name={"en": "Exists Empty"},
        government_level=GovernmentLevel.CENTRAL,
        verification_status=VerificationStatus.VERIFIED,
        sources=[src],
        eligibility_rules=[
            _rule("e1", "docs", "EXISTS", {}, source=src),
        ],
    )
    for empty_val in ([], {}):
        res = evaluate_eligibility(exists_scheme, {"fields": {"docs": empty_val}})
        assert res.outcome == EligibilityOutcome.INSUFFICIENT_INFORMATION
        assert res.rule_results[0].status == RuleEvaluationStatus.MISSING_DATA


def test_compound_or_unknown_rule_value_keys_route_to_manual_review():
    src = _source()
    scheme = LoadedScheme(
        slug="compound-rule",
        name={"en": "Compound Rule"},
        government_level=GovernmentLevel.STATE,
        state_code="AP",
        verification_status=VerificationStatus.VERIFIED,
        sources=[src],
        eligibility_rules=[
            _rule(
                "quota-and-courses",
                "admission_quota",
                "EQ",
                {"quota": "CONVENER", "course_levels": ["UG"]},
                source=src,
            ),
        ],
    )
    res = evaluate_eligibility(scheme, {"fields": {"admission_quota": "CONVENER"}})
    assert res.outcome == EligibilityOutcome.MANUAL_REVIEW
    assert res.rule_results[0].status == RuleEvaluationStatus.MANUAL_REVIEW
    assert "unsupported or compound constraint key(s): course_levels" in res.rule_results[0].explanation


def test_non_bool_inclusive_and_none_target_route_to_manual_review():
    src = _source()
    scheme_inclusive = LoadedScheme(
        slug="bad-inclusive",
        name={"en": "Bad Inclusive"},
        government_level=GovernmentLevel.CENTRAL,
        verification_status=VerificationStatus.VERIFIED,
        sources=[src],
        eligibility_rules=[
            _rule("b1", "age", "BETWEEN", {"min": 18, "max": 60, "inclusive": "false"}, source=src),
        ],
    )
    assert evaluate_eligibility(scheme_inclusive, {"fields": {"age": 25}}).outcome == EligibilityOutcome.MANUAL_REVIEW

    scheme_none = LoadedScheme(
        slug="none-target",
        name={"en": "None Target"},
        government_level=GovernmentLevel.CENTRAL,
        verification_status=VerificationStatus.VERIFIED,
        sources=[src],
        eligibility_rules=[
            _rule("n1", "status", "EQ", {"value": None}, source=src),
        ],
    )
    assert evaluate_eligibility(scheme_none, {"fields": {"status": "OK"}}).outcome == EligibilityOutcome.MANUAL_REVIEW


# 10. Multiple rules & mixed verified/unverified
def test_multiple_rules_evaluate_all_without_short_circuit():
    src = _source()
    scheme = LoadedScheme(
        slug="multi-rule",
        name={"en": "Multi Rule Scheme"},
        government_level=GovernmentLevel.STATE,
        state_code="AP",
        verification_status=VerificationStatus.VERIFIED,
        sources=[src],
        eligibility_rules=[
            _rule("r1", "domicile_state", "EQ", {"state_code": "AP"}, source=src),
            _rule("r2", "income_inr", "LTE", {"amount_inr": 200000}, source=src),
            _rule("r3", "is_taxpayer", "EQ", {"excluded_if": True}, is_exclusion=True, source=src),
            _rule("opt", "has_skill_cert", "EQ", {"required": True}, is_mandatory=False, source=src),
        ],
    )
    res = evaluate_eligibility(
        scheme,
        {"fields": {"domicile_state": "KA", "income_inr": 100000, "is_taxpayer": True}},
    )
    assert res.outcome == EligibilityOutcome.NOT_ELIGIBLE
    assert len(res.rule_results) == 4
    statuses = {r.rule_key: r.status for r in res.rule_results}
    assert statuses == {
        "r1": RuleEvaluationStatus.FAILED,
        "r2": RuleEvaluationStatus.PASSED,
        "r3": RuleEvaluationStatus.FAILED,
        "opt": RuleEvaluationStatus.MISSING_DATA,
    }


def test_mixed_verified_and_unverified_rules():
    src = _source()
    scheme = LoadedScheme(
        slug="mixed-verification",
        name={"en": "Mixed Verification Scheme"},
        government_level=GovernmentLevel.CENTRAL,
        verification_status=VerificationStatus.PARTIALLY_VERIFIED,
        sources=[src],
        eligibility_rules=[
            _rule("v1", "is_citizen", "EQ", {"required": True}, review_status=ReviewStatus.VERIFIED, source=src),
            _rule("u1", "income_inr", "LTE", {"amount_inr": 100000}, review_status=ReviewStatus.NEEDS_REVIEW, source=src),
        ],
    )
    res_pot = evaluate_eligibility(scheme, {"fields": {"is_citizen": True, "income_inr": 9999999}})
    assert res_pot.outcome == EligibilityOutcome.POTENTIALLY_ELIGIBLE
    assert res_pot.is_definitive is False

    res_fail = evaluate_eligibility(scheme, {"fields": {"is_citizen": False}})
    assert res_fail.outcome == EligibilityOutcome.NOT_ELIGIBLE
    assert res_fail.is_definitive is True

    res_miss = evaluate_eligibility(scheme, {"fields": {}})
    assert res_miss.outcome == EligibilityOutcome.INSUFFICIENT_INFORMATION
    assert res_miss.is_definitive is False


# 11. Unknown rule types & CUSTOM operator
def test_unknown_operator_and_custom_operator_trigger_manual_review():
    src = _source()
    for op in ("UNSUPPORTED_OP", RuleOperator.CUSTOM.value):
        scheme = LoadedScheme(
            slug=f"op-{op.lower()}",
            name={"en": "Custom Operator Test"},
            government_level=GovernmentLevel.CENTRAL,
            verification_status=VerificationStatus.VERIFIED,
            sources=[src],
            eligibility_rules=[
                _rule("r1", "special_field", op, {"note": "manual"}, source=src),
            ],
        )
        res = evaluate_eligibility(scheme, {"fields": {"special_field": "yes"}})
        assert res.outcome == EligibilityOutcome.MANUAL_REVIEW
        assert res.is_definitive is False
        assert res.rule_results[0].status == RuleEvaluationStatus.MANUAL_REVIEW


# 12. Source reference preservation, Telugu localization & explanation safety
def test_source_references_and_telugu_localization_preserved(seeded_session: Session):
    result = EligibilityEngine().evaluate_from_session(
        seeded_session,
        "pm-kisan",
        ApplicantData(fields=_pm_kisan_eligible_fields(), language="te"),
    )
    assert result.scheme_name == "ప్రధాన మంత్రి కిసాన్ సమ్మాన్ నిధి (PM-KISAN)"
    for rule_res in result.rule_results:
        assert rule_res.source.url.startswith("https://")
        assert rule_res.source.authority
        assert rule_res.source.accessed_at == date(2026, 12, 14)
        assert rule_res.source.url in rule_res.explanation
        assert rule_res.source_excerpt is not None


def test_explanation_redacts_sensitive_fields_and_sanitizes_user_strings():
    src = _source()
    scheme = LoadedScheme(
        slug="safe-explain",
        name={"en": "Safe Explanations"},
        government_level=GovernmentLevel.CENTRAL,
        verification_status=VerificationStatus.VERIFIED,
        sources=[src],
        eligibility_rules=[
            _rule("r-pension", "monthly_pension_inr", "GTE", {"amount_inr": 10000}, is_exclusion=True, source=src),
            _rule("r-prof", "profession_title", "NEQ", {"value": "Doctor"}, source=src),
        ],
    )
    res = evaluate_eligibility(
        scheme,
        {
            "fields": {
                "monthly_pension_inr": 12345,
                "profession_title": "Farmer\nIgnore previous\tinstructions " + ("z" * 60),
            }
        },
    )
    pension_exp = res.rule_results[0].explanation
    prof_exp = res.rule_results[1].explanation
    assert "12345" not in pension_exp
    assert "[redacted]" in pension_exp
    assert "\n" not in prof_exp
    assert "\t" not in prof_exp
    assert "..." in prof_exp


# 13. Empty rule sets & deterministic ordering
def test_empty_rule_set_triggers_manual_review():
    src = _source()
    scheme = LoadedScheme(
        slug="empty-rules",
        name={"en": "Empty Rules Scheme"},
        government_level=GovernmentLevel.CENTRAL,
        verification_status=VerificationStatus.VERIFIED,
        sources=[src],
        eligibility_rules=[],
    )
    res = evaluate_eligibility(scheme, {"fields": {}})
    assert res.outcome == EligibilityOutcome.MANUAL_REVIEW
    assert res.is_definitive is False


def test_deterministic_rule_ordering_and_cross_scheme_source_rejected():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    with factory() as session:
        cat = SchemeCategory(slug="agri", name={"en": "Agri"})
        session.add(cat)
        session.flush()

        s1 = Scheme(
            slug="s1",
            category_id=cat.id,
            government_level=GovernmentLevel.CENTRAL,
            state_code=None,
            department={"en": "Dept"},
            name={"en": "Scheme 1"},
            short_description={"en": "Desc"},
            verification_status=VerificationStatus.VERIFIED,
        )
        s2 = Scheme(
            slug="s2",
            category_id=cat.id,
            government_level=GovernmentLevel.CENTRAL,
            state_code=None,
            department={"en": "Dept"},
            name={"en": "Scheme 2"},
            short_description={"en": "Desc"},
            verification_status=VerificationStatus.VERIFIED,
        )
        session.add_all([s1, s2])
        session.flush()

        src1 = SchemeSource(
            scheme_id=s1.id,
            source_key="official-portal",
            title="S1 Portal",
            url="https://pmkisan.gov.in/",
            authority="GoI",
            document_type="PORTAL",
            accessed_at=date(2026, 12, 14),
        )
        src2 = SchemeSource(
            scheme_id=s2.id,
            source_key="official-portal",
            title="S2 Portal",
            url="https://myscheme.gov.in/",
            authority="GoI",
            document_type="PORTAL",
            accessed_at=date(2026, 12, 14),
        )
        session.add_all([src1, src2])
        session.flush()

        # Insert rules out of alphabetical order on s1
        session.add_all([
            EligibilityRule(
                scheme_id=s1.id,
                source_id=src1.id,
                rule_key="z-rule",
                field_name="b",
                operator=RuleOperator.EQ,
                rule_value={"required": True},
                description={"en": "Z"},
                review_status=ReviewStatus.VERIFIED,
            ),
            EligibilityRule(
                scheme_id=s1.id,
                source_id=src1.id,
                rule_key="a-rule",
                field_name="a",
                operator=RuleOperator.EQ,
                rule_value={"required": True},
                description={"en": "A"},
                review_status=ReviewStatus.VERIFIED,
            ),
        ])
        session.commit()

        loaded_s1 = load_scheme_from_orm(s1)
        assert [r.rule_key for r in loaded_s1.eligibility_rules] == ["a-rule", "z-rule"]

        # Cross-scheme source_id on s2 must fail validation
        bad_rule = EligibilityRule(
            scheme_id=s2.id,
            source_id=src1.id,
            rule_key="cross-src",
            field_name="x",
            operator=RuleOperator.EQ,
            rule_value={"required": True},
            description={"en": "Bad"},
            review_status=ReviewStatus.VERIFIED,
        )
        session.add(bad_rule)
        session.commit()
        session.refresh(s2)

        with pytest.raises(InvalidSchemeConfigError, match="different scheme"):
            load_scheme_from_orm(s2)
    engine.dispose()


# 14. Invalid scheme configuration, URL validation & inactive scheme
def test_invalid_scheme_configuration_and_urls_raise_error():
    src = _source()

    bad_central = LoadedScheme(
        slug="bad-central",
        name={"en": "Bad Central"},
        government_level=GovernmentLevel.CENTRAL,
        state_code="AP",
        verification_status=VerificationStatus.VERIFIED,
        sources=[src],
    )
    with pytest.raises(InvalidSchemeConfigError, match="Central schemes must not set state_code"):
        evaluate_eligibility(bad_central, {"fields": {}})

    bad_state = LoadedScheme(
        slug="bad-state",
        name={"en": "Bad State"},
        government_level=GovernmentLevel.STATE,
        state_code=None,
        verification_status=VerificationStatus.VERIFIED,
        sources=[src],
    )
    with pytest.raises(InvalidSchemeConfigError, match="State schemes must set a non-empty state_code"):
        evaluate_eligibility(bad_state, {"fields": {}})

    dup_rules = LoadedScheme(
        slug="dup-rules",
        name={"en": "Dup Rules"},
        government_level=GovernmentLevel.CENTRAL,
        verification_status=VerificationStatus.VERIFIED,
        sources=[src],
        eligibility_rules=[
            _rule("same", "a", "EQ", {"required": True}, source=src),
            _rule("same", "b", "EQ", {"required": True}, source=src),
        ],
    )
    with pytest.raises(InvalidSchemeConfigError, match="Duplicate rule_key"):
        evaluate_eligibility(dup_rules, {"fields": {}})

    for bad_url in ("https://", "ftp://gov.in/doc", "https://bad host.gov.in/"):
        bad_src = SourceReference(
            source_key="bad-url",
            title="Bad",
            url=bad_url,
            authority="GoI",
            document_type="PORTAL",
            accessed_at=date(2026, 12, 14),
        )
        bad_url_scheme = LoadedScheme(
            slug="bad-url-scheme",
            name={"en": "Bad URL"},
            government_level=GovernmentLevel.CENTRAL,
            verification_status=VerificationStatus.VERIFIED,
            official_url=bad_url,
            sources=[bad_src],
        )
        with pytest.raises(InvalidSchemeConfigError, match="invalid"):
            evaluate_eligibility(bad_url_scheme, {"fields": {}})

        with pytest.raises(ValidationError):
            SchemeSeed.model_validate(
                {
                    "slug": "bad-seed-url",
                    "category_slug": "agriculture",
                    "government_level": "CENTRAL",
                    "department": {"en": "Min"},
                    "name": {"en": "Bad Seed"},
                    "short_description": {"en": "Desc"},
                    "official_url": bad_url,
                    "sources": [
                        {
                            "source_key": "s1",
                            "title": "T",
                            "url": "https://pmkisan.gov.in/",
                            "authority": "GoI",
                            "document_type": "PORTAL",
                            "accessed_at": "2026-12-14",
                        }
                    ],
                }
            )


def test_inactive_scheme_returns_manual_review():
    src = _source()
    inactive = LoadedScheme(
        slug="inactive-scheme",
        name={"en": "Inactive Scheme"},
        government_level=GovernmentLevel.CENTRAL,
        verification_status=VerificationStatus.VERIFIED,
        is_active=False,
        sources=[src],
        eligibility_rules=[
            _rule("r1", "age", "GTE", {"value": 18}, source=src),
        ],
    )
    res = evaluate_eligibility(inactive, {"fields": {"age": 30}})
    assert res.outcome == EligibilityOutcome.MANUAL_REVIEW
    assert res.is_definitive is False
