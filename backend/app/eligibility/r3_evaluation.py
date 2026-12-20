"""Deterministic R3 eligibility engine evaluation suite (>= 24 realistic citizen profiles).

Explicitly distinguishes deterministic rule-engine accuracy against documented scheme rules
from real-world government approval/disbursement outcomes.

Usage (from backend/):
    python -m app.eligibility.r3_evaluation
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.seed import seed_database
from app.eligibility import ApplicantData, EligibilityEngine, EligibilityOutcome
from app.models import Base

DOCS_DIR = Path(__file__).resolve().parents[2] / "docs"
REPORT_JSON_PATH = DOCS_DIR / "r3_evaluation_report.json"
REPORT_MD_PATH = DOCS_DIR / "r3_evaluation_report.md"


@dataclass(frozen=True)
class EvaluationProfile:
    profile_id: str
    category: str
    scheme_slug: str
    description: str
    fields: dict[str, Any]
    document_fields: dict[str, Any]
    exemptions: list[str]
    verified_exemptions: list[str]
    expected_outcome: str


def _pm_kisan_base(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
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
    base.update(overrides)
    return base


R3_EVALUATION_PROFILES: tuple[EvaluationProfile, ...] = (
    # --- Eligible profiles ---
    EvaluationProfile(
        profile_id="R3-01",
        category="eligible",
        scheme_slug="pm-kisan",
        description="Small landholding farmer in AP with e-KYC and seeded bank, no exclusions",
        fields=_pm_kisan_base(domicile_state="AP"),
        document_fields={},
        exemptions=[],
        verified_exemptions=[],
        expected_outcome=EligibilityOutcome.ELIGIBLE.value,
    ),
    EvaluationProfile(
        profile_id="R3-02",
        category="boundary_eligible",
        scheme_slug="pm-kisan",
        description="Retired farmer with monthly pension ₹9,999 (just below ₹10,000 exclusion)",
        fields=_pm_kisan_base(monthly_pension_inr=9999),
        document_fields={},
        exemptions=[],
        verified_exemptions=[],
        expected_outcome=EligibilityOutcome.ELIGIBLE.value,
    ),
    EvaluationProfile(
        profile_id="R3-03",
        category="eligible_exemption",
        scheme_slug="pm-kisan",
        description="Retired Group D employee with verified statutory exemption",
        fields=_pm_kisan_base(is_government_or_psu_employee=True, monthly_pension_inr=12000),
        document_fields={"exempt_category": "Group D"},
        exemptions=[],
        verified_exemptions=["Group D"],
        expected_outcome=EligibilityOutcome.ELIGIBLE.value,
    ),
    EvaluationProfile(
        profile_id="R3-04",
        category="boundary_eligible",
        scheme_slug="pmjdy",
        description="Minor aged exactly 10 with valid KYC opening PMJDY BSBD account",
        fields={"is_indian_resident": True, "age": 10, "has_valid_kyc_document": True},
        document_fields={},
        exemptions=[],
        verified_exemptions=[],
        expected_outcome=EligibilityOutcome.ELIGIBLE.value,
    ),
    EvaluationProfile(
        profile_id="R3-05",
        category="boundary_eligible",
        scheme_slug="pmjjby",
        description="Adult aged exactly 50 enrolling in PMJJBY life cover",
        fields={
            "age": 50,
            "has_savings_bank_or_post_office_account": True,
            "aadhaar_linked_bank_account": True,
            "consent_for_auto_debit": True,
        },
        document_fields={},
        exemptions=[],
        verified_exemptions=[],
        expected_outcome=EligibilityOutcome.ELIGIBLE.value,
    ),
    EvaluationProfile(
        profile_id="R3-06",
        category="boundary_eligible",
        scheme_slug="pmsby",
        description="Senior aged exactly 70 enrolling in PMSBY accidental cover",
        fields={
            "age": 70,
            "has_savings_bank_or_post_office_account": True,
            "consent_for_auto_debit": True,
        },
        document_fields={},
        exemptions=[],
        verified_exemptions=[],
        expected_outcome=EligibilityOutcome.ELIGIBLE.value,
    ),
    EvaluationProfile(
        profile_id="R3-07",
        category="boundary_eligible",
        scheme_slug="atal-pension-yojana",
        description="Unorganized worker aged 40 (upper inclusive limit), non-taxpayer",
        fields={
            "is_indian_citizen": True,
            "age": 40,
            "has_savings_bank_or_post_office_account": True,
            "is_income_tax_payer": False,
        },
        document_fields={},
        exemptions=[],
        verified_exemptions=[],
        expected_outcome=EligibilityOutcome.ELIGIBLE.value,
    ),
    EvaluationProfile(
        profile_id="R3-08",
        category="boundary_eligible",
        scheme_slug="sukanya-samriddhi-yojana",
        description="Resident family with 9-year-old girl child and 1 existing SSY account",
        fields={
            "is_indian_resident": True,
            "beneficiary_is_girl_child": True,
            "girl_child_age_years": 9,
            "existing_ssy_accounts_in_family": 1,
        },
        document_fields={},
        exemptions=[],
        verified_exemptions=[],
        expected_outcome=EligibilityOutcome.ELIGIBLE.value,
    ),
    EvaluationProfile(
        profile_id="R3-09",
        category="eligible",
        scheme_slug="pm-svanidhi",
        description="Urban street vendor holding CoV/LoR and Aadhaar-linked bank account",
        fields={
            "is_urban_street_vendor": True,
            "has_vending_certificate_or_lor": True,
            "has_aadhaar_linked_bank_account": True,
        },
        document_fields={},
        exemptions=[],
        verified_exemptions=[],
        expected_outcome=EligibilityOutcome.ELIGIBLE.value,
    ),
    EvaluationProfile(
        profile_id="R3-10",
        category="eligible",
        scheme_slug="pm-vishwakarma",
        description="Traditional artisan aged 34, non-govt, no similar credit in past 5 years",
        fields={
            "is_traditional_artisan_or_craftsperson": True,
            "age": 34,
            "is_government_employee": False,
            "availed_similar_central_credit_scheme_last_5_years": False,
        },
        document_fields={},
        exemptions=[],
        verified_exemptions=[],
        expected_outcome=EligibilityOutcome.ELIGIBLE.value,
    ),
    EvaluationProfile(
        profile_id="R3-11",
        category="boundary_eligible",
        scheme_slug="pm-mudra-yojana",
        description="Non-farm micro enterprise requesting exactly ₹20,00,000, clean credit",
        fields={
            "is_indian_citizen": True,
            "is_non_farm_micro_or_small_enterprise": True,
            "credit_requirement_inr": 2000000,
            "is_bank_loan_defaulter": False,
        },
        document_fields={},
        exemptions=[],
        verified_exemptions=[],
        expected_outcome=EligibilityOutcome.ELIGIBLE.value,
    ),
    EvaluationProfile(
        profile_id="R3-12",
        category="eligible",
        scheme_slug="mgnrega",
        description="Rural adult household member willing to do unskilled manual work",
        fields={
            "is_indian_citizen": True,
            "is_rural_household_member": True,
            "age": 29,
            "willing_to_do_unskilled_manual_work": True,
        },
        document_fields={},
        exemptions=[],
        verified_exemptions=[],
        expected_outcome=EligibilityOutcome.ELIGIBLE.value,
    ),
    EvaluationProfile(
        profile_id="R3-13",
        category="boundary_eligible",
        scheme_slug="senior-citizen-savings-scheme",
        description="Resident senior aged exactly 60, non-NRI/HUF",
        fields={"is_indian_resident": True, "age": 60, "is_nri_or_huf": False},
        document_fields={},
        exemptions=[],
        verified_exemptions=[],
        expected_outcome=EligibilityOutcome.ELIGIBLE.value,
    ),
    EvaluationProfile(
        profile_id="R3-14",
        category="eligible",
        scheme_slug="pm-surya-ghar",
        description="Resident homeowner with valid DISCOM connection and no prior solar subsidy",
        fields={
            "is_indian_resident": True,
            "owns_residential_house_with_suitable_roof": True,
            "has_valid_residential_electricity_connection": True,
            "previously_availed_solar_rooftop_subsidy": False,
        },
        document_fields={},
        exemptions=[],
        verified_exemptions=[],
        expected_outcome=EligibilityOutcome.ELIGIBLE.value,
    ),
    # --- Ineligible & boundary ineligible profiles ---
    EvaluationProfile(
        profile_id="R3-15",
        category="boundary_ineligible",
        scheme_slug="pm-kisan",
        description="Retired farmer with monthly pension exactly ₹10,000 (excluded threshold)",
        fields=_pm_kisan_base(monthly_pension_inr=10000),
        document_fields={},
        exemptions=[],
        verified_exemptions=[],
        expected_outcome=EligibilityOutcome.NOT_ELIGIBLE.value,
    ),
    EvaluationProfile(
        profile_id="R3-16",
        category="ineligible",
        scheme_slug="pm-kisan",
        description="Practicing doctor owning farmland (excluded registered professional)",
        fields=_pm_kisan_base(is_registered_practicing_professional="Doctor"),
        document_fields={},
        exemptions=[],
        verified_exemptions=[],
        expected_outcome=EligibilityOutcome.NOT_ELIGIBLE.value,
    ),
    EvaluationProfile(
        profile_id="R3-17",
        category="boundary_ineligible",
        scheme_slug="pmjjby",
        description="Applicant aged 51 (above PMJJBY entry limit of 50)",
        fields={
            "age": 51,
            "has_savings_bank_or_post_office_account": True,
            "aadhaar_linked_bank_account": True,
            "consent_for_auto_debit": True,
        },
        document_fields={},
        exemptions=[],
        verified_exemptions=[],
        expected_outcome=EligibilityOutcome.NOT_ELIGIBLE.value,
    ),
    EvaluationProfile(
        profile_id="R3-18",
        category="boundary_ineligible",
        scheme_slug="atal-pension-yojana",
        description="Income-tax payer aged 32 (excluded since Oct 2022)",
        fields={
            "is_indian_citizen": True,
            "age": 32,
            "has_savings_bank_or_post_office_account": True,
            "is_income_tax_payer": True,
        },
        document_fields={},
        exemptions=[],
        verified_exemptions=[],
        expected_outcome=EligibilityOutcome.NOT_ELIGIBLE.value,
    ),
    EvaluationProfile(
        profile_id="R3-19",
        category="boundary_ineligible",
        scheme_slug="sukanya-samriddhi-yojana",
        description="Girl child aged exactly 10 (must be strictly below 10)",
        fields={
            "is_indian_resident": True,
            "beneficiary_is_girl_child": True,
            "girl_child_age_years": 10,
            "existing_ssy_accounts_in_family": 0,
        },
        document_fields={},
        exemptions=[],
        verified_exemptions=[],
        expected_outcome=EligibilityOutcome.NOT_ELIGIBLE.value,
    ),
    EvaluationProfile(
        profile_id="R3-20",
        category="ineligible",
        scheme_slug="ap-post-matric-scholarship-rtf-mtf",
        description="Telangana resident applying to AP-only state scholarship",
        fields={"domicile_state": "TS"},
        document_fields={},
        exemptions=[],
        verified_exemptions=[],
        expected_outcome=EligibilityOutcome.NOT_ELIGIBLE.value,
    ),
    # --- Missing information, conflict, and official verification required ---
    EvaluationProfile(
        profile_id="R3-21",
        category="incomplete",
        scheme_slug="pm-kisan",
        description="Farmer missing Aadhaar e-KYC and seeded bank answers (must not assume false)",
        fields={
            "landholding_farmer_family": True,
            "is_institutional_landholder": False,
        },
        document_fields={},
        exemptions=[],
        verified_exemptions=[],
        expected_outcome=EligibilityOutcome.INSUFFICIENT_INFORMATION.value,
    ),
    EvaluationProfile(
        profile_id="R3-22",
        category="needs_official_verification",
        scheme_slug="ap-post-matric-scholarship-rtf-mtf",
        description="AP student passes verified domicile rule; G.O. income/attendance rules NEEDS_REVIEW",
        fields={"domicile_state": "AP"},
        document_fields={},
        exemptions=[],
        verified_exemptions=[],
        expected_outcome=EligibilityOutcome.POTENTIALLY_ELIGIBLE.value,
    ),
    EvaluationProfile(
        profile_id="R3-23",
        category="needs_official_verification",
        scheme_slug="pm-ujjwala-yojana",
        description="Adult woman age 28 without existing LPG; BPL/SECC category NEEDS_REVIEW",
        fields={
            "is_adult_woman": True,
            "age": 28,
            "household_has_existing_lpg_connection": False,
        },
        document_fields={},
        exemptions=[],
        verified_exemptions=[],
        expected_outcome=EligibilityOutcome.POTENTIALLY_ELIGIBLE.value,
    ),
    EvaluationProfile(
        profile_id="R3-24",
        category="conflicting",
        scheme_slug="ap-deepam-2-free-lpg",
        description="Conflicting state_code ('TS') vs domicile_state ('AP')",
        fields={
            "state_code": "TS",
            "domicile_state": "AP",
            "has_active_domestic_lpg_connection": True,
        },
        document_fields={},
        exemptions=[],
        verified_exemptions=[],
        expected_outcome=EligibilityOutcome.MANUAL_REVIEW.value,
    ),
)


def run_r3_evaluation() -> dict[str, Any]:
    """Run all R3 test profiles against a fresh seeded in-memory SQLite database."""
    engine_db = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine_db, "connect")
    def _enable_fks(dbapi_conn, _record):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    Base.metadata.create_all(engine_db)
    factory = sessionmaker(bind=engine_db, autoflush=False, expire_on_commit=False)
    evaluator = EligibilityEngine()
    results: list[dict[str, Any]] = []
    by_category: dict[str, dict[str, int]] = {}
    by_outcome: dict[str, int] = {}

    try:
        with factory() as session:
            seed_database(session)
            for profile in R3_EVALUATION_PROFILES:
                applicant = ApplicantData(
                    fields=profile.fields,
                    document_fields=profile.document_fields,
                    exemptions=profile.exemptions,
                    verified_exemptions=profile.verified_exemptions,
                    language="en",
                )
                assessment = evaluator.evaluate_from_session(session, profile.scheme_slug, applicant)
                actual = assessment.outcome.value
                passed = actual == profile.expected_outcome

                cat_stats = by_category.setdefault(profile.category, {"total": 0, "passed": 0})
                cat_stats["total"] += 1
                if passed:
                    cat_stats["passed"] += 1
                by_outcome[actual] = by_outcome.get(actual, 0) + 1

                results.append(
                    {
                        **asdict(profile),
                        "actual_outcome": actual,
                        "passed": passed,
                        "is_definitive": assessment.is_definitive,
                        "verified_rules_count": assessment.verified_rules_count,
                        "unverified_rules_count": assessment.unverified_rules_count,
                        "missing_fields": assessment.missing_fields,
                    }
                )
    finally:
        engine_db.dispose()

    total = len(results)
    passed_count = sum(1 for item in results if item["passed"])
    accuracy = round(passed_count / total, 4) if total else 0.0

    return {
        "evaluated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "total_profiles": total,
        "passed_profiles": passed_count,
        "failed_profiles": total - passed_count,
        "rule_engine_accuracy": accuracy,
        "target_accuracy": 0.90,
        "meets_target": accuracy >= 0.90,
        "by_category": by_category,
        "outcome_distribution": dict(sorted(by_outcome.items())),
        "honesty_disclosure": (
            "This score measures deterministic rule-engine conformance against the documented, "
            "source-cited scheme rules stored in SchemeProof AI's database (including boundary, "
            "conflict, missing-data, and NEEDS_REVIEW checks). It does NOT represent real-world "
            "government application approval accuracy, which depends on official field verification, "
            "active Government Orders, and departmental authority decisions."
        ),
        "profiles": results,
    }


def write_r3_reports(report: dict[str, Any]) -> None:
    DOCS_DIR.mkdir(parents=True, exist_ok=True)
    REPORT_JSON_PATH.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    lines = [
        "# SchemeProof AI — R3 Deterministic Eligibility Engine Evaluation Report",
        "",
        f"- **Evaluated at:** `{report['evaluated_at']}`",
        f"- **Total test profiles:** `{report['total_profiles']}`",
        f"- **Passed / Failed:** `{report['passed_profiles']} / {report['failed_profiles']}`",
        f"- **Rule-engine conformance accuracy:** `{report['rule_engine_accuracy'] * 100:.2f}%` (Target: `>= 90%`)",
        f"- **Meets target:** `{'YES' if report['meets_target'] else 'NO'}`",
        "",
        "## Honesty Disclosure",
        "",
        report["honesty_disclosure"],
        "",
        "## Breakdown by Category",
        "",
        "| Category | Passed | Total | Accuracy |",
        "| --- | ---: | ---: | ---: |",
    ]
    for cat, stats in sorted(report["by_category"].items()):
        acc = (stats["passed"] / stats["total"]) * 100 if stats["total"] else 0.0
        lines.append(f"| `{cat}` | {stats['passed']} | {stats['total']} | {acc:.1f}% |")

    lines.extend(
        [
            "",
            "## Profile-by-Profile Results",
            "",
            "| ID | Scheme | Category | Expected | Actual | Result |",
            "| --- | --- | --- | --- | --- | --- |",
        ]
    )
    for item in report["profiles"]:
        lines.append(
            f"| `{item['profile_id']}` | `{item['scheme_slug']}` | `{item['category']}` | "
            f"`{item['expected_outcome']}` | `{item['actual_outcome']}` | "
            f"{'PASS' if item['passed'] else 'FAIL'} |"
        )

    REPORT_MD_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    report = run_r3_evaluation()
    write_r3_reports(report)
    print(
        f"R3 evaluation complete: {report['passed_profiles']}/{report['total_profiles']} "
        f"({report['rule_engine_accuracy'] * 100:.2f}%) — reports written to {DOCS_DIR}"
    )


if __name__ == "__main__":
    main()
