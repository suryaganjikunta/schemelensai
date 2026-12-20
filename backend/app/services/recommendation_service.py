"""Personalized scheme recommendation engine backed by the deterministic eligibility engine."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.eligibility import ApplicantData, EligibilityEngine, EligibilityOutcome, RuleEvaluationStatus
from app.models import EligibilityRule, RequiredDocument, Scheme
from app.services.scheme_service import get_official_application_process
from app.services.source_registry_service import compute_source_freshness

OccupationType = Literal[
    "farmer",
    "student",
    "worker",
    "street_vendor",
    "artisan",
    "entrepreneur",
    "senior_citizen",
    "homemaker",
    "other",
]
GenderOption = Literal["female", "male", "other", "prefer_not_to_say"]
EducationLevel = Literal["school", "iti_polytechnic", "undergraduate", "postgraduate", "phd", "none"]
CasteCategory = Literal[
    "SC",
    "ST",
    "BC",
    "OBC",
    "EBC",
    "EWS",
    "GENERAL",
    "MINORITY",
    "KAPU",
    "PREFER_NOT_TO_SAY",
]
HousingType = Literal["kutcha_or_homeless", "owned_pucca", "rented", "prefer_not_to_say"]

_NON_GUARANTEE_DISCLAIMER = (
    "Recommendations are based strictly on deterministic rules for the profile attributes you supplied. "
    "Missing rules are never assumed. Final approval always rests with the official government authority."
)

_OCCUPATION_CATEGORY_HINTS: dict[str, tuple[str, ...]] = {
    "farmer": ("agriculture", "farmer", "farmers"),
    "student": ("education", "scholarship"),
    "worker": ("employment", "rural", "livelihood"),
    "street_vendor": ("livelihood", "credit", "micro", "vendor"),
    "artisan": ("livelihood", "skill", "artisan", "micro"),
    "entrepreneur": ("credit", "micro", "business", "enterprise"),
    "senior_citizen": ("pension", "senior", "social-security"),
    "homemaker": ("women", "energy", "household", "welfare"),
}


class SchemeRecommendRequest(BaseModel):
    """Privacy-minimized citizen profile (no Aadhaar, PAN, OTP, phone, or bank fields)."""

    model_config = ConfigDict(extra="forbid")

    age: int | None = Field(default=None, ge=0, le=120)
    state_code: str | None = Field(default=None, min_length=2, max_length=10)
    district: str | None = Field(default=None, min_length=2, max_length=80)
    occupation: OccupationType | None = None
    gender: GenderOption | None = None
    annual_income_inr: int | None = Field(default=None, ge=0, le=100_000_000)
    is_student: bool | None = None
    education_level: EducationLevel | None = None
    caste_category: CasteCategory | None = None
    is_farmer: bool | None = None
    has_disability: bool | None = None
    housing_type: HousingType | None = None
    is_rural: bool | None = None
    has_girl_child: bool | None = None
    has_bpl_or_rice_card: bool | None = None
    language: Literal["en", "te", "hi"] = "en"


def _detect_profile_conflicts(profile: SchemeRecommendRequest) -> list[str]:
    conflicts: list[str] = []
    if profile.is_student is False and profile.occupation == "student":
        conflicts.append("Occupation is set to 'student' while student status is marked No.")
    if profile.is_farmer is False and profile.occupation == "farmer":
        conflicts.append("Occupation is set to 'farmer' while farmer status is marked No.")
    if profile.age is not None and profile.age < 18 and profile.occupation == "senior_citizen":
        conflicts.append("Age is below 18 while occupation is set to 'senior_citizen'.")
    return conflicts


def _build_applicant_fields(profile: SchemeRecommendRequest) -> dict[str, Any]:
    """Map ONLY user-provided attributes onto real deterministic scheme rule fields."""
    fields: dict[str, Any] = {}
    if profile.age is not None:
        fields["age"] = profile.age
    if profile.state_code is not None:
        fields["domicile_state"] = profile.state_code.strip().upper()
    if profile.annual_income_inr is not None:
        fields["annual_family_income_inr"] = profile.annual_income_inr
    if profile.gender == "female" and profile.age is not None and profile.age >= 18:
        fields["is_adult_woman"] = True
    if profile.gender == "male":
        fields["is_adult_woman"] = False
    if profile.has_girl_child is not None:
        fields["beneficiary_is_girl_child"] = profile.has_girl_child
    if profile.has_bpl_or_rice_card is True:
        fields["belongs_to_eligible_bpl_secc_category"] = True
        fields["holds_eligible_ap_rice_card_and_ekyc"] = True
    elif profile.has_bpl_or_rice_card is False:
        fields["belongs_to_eligible_bpl_secc_category"] = False

    if profile.is_student is not None:
        fields["is_student"] = profile.is_student
    if profile.caste_category is not None and profile.caste_category != "PREFER_NOT_TO_SAY":
        fields["social_category"] = profile.caste_category
    if profile.is_rural is not None:
        fields["is_rural_household_member"] = profile.is_rural
    if profile.housing_type == "owned_pucca":
        fields["owns_residential_house_with_suitable_roof"] = True
    elif profile.housing_type in {"kutcha_or_homeless", "rented"}:
        fields["owns_residential_house_with_suitable_roof"] = False

    if profile.is_farmer is True:
        fields["landholding_farmer_family"] = True
    elif profile.is_farmer is False:
        fields["landholding_farmer_family"] = False

    occ = profile.occupation
    if occ == "farmer" and "landholding_farmer_family" not in fields:
        fields["landholding_farmer_family"] = True
    elif occ == "street_vendor":
        fields["is_urban_street_vendor"] = True
    elif occ == "artisan":
        fields["is_traditional_artisan_or_craftsperson"] = True
    elif occ == "entrepreneur":
        fields["is_non_farm_micro_or_small_enterprise"] = True
    elif occ == "worker":
        fields.setdefault("is_rural_household_member", True)
        fields["willing_to_do_unskilled_manual_work"] = True
    return fields


_OUTCOME_RANK: dict[str, int] = {
    EligibilityOutcome.ELIGIBLE.value: 4,
    EligibilityOutcome.POTENTIALLY_ELIGIBLE.value: 3,
    EligibilityOutcome.INSUFFICIENT_INFORMATION.value: 2,
    EligibilityOutcome.MANUAL_REVIEW.value: 1,
}


def recommend_schemes_for_profile(
    session: Session,
    profile: SchemeRecommendRequest,
) -> dict[str, Any]:
    """Evaluate all active schemes deterministically against a privacy-minimized profile."""
    stmt = (
        select(Scheme)
        .where(Scheme.is_active.is_(True))
        .order_by(Scheme.slug.asc())
        .options(
            selectinload(Scheme.category),
            selectinload(Scheme.sources),
            selectinload(Scheme.eligibility_rules).selectinload(EligibilityRule.source),
            selectinload(Scheme.required_documents).selectinload(RequiredDocument.source),
        )
    )
    schemes = list(session.scalars(stmt).all())
    applicant_fields = _build_applicant_fields(profile)
    # Deterministic engine currently supports 'en'/'te'; use 'en' framing for 'hi' safely.
    engine_lang: Literal["en", "te"] = "te" if profile.language == "te" else "en"
    applicant = ApplicantData(fields=applicant_fields, language=engine_lang)
    engine = EligibilityEngine()

    normalized_state = profile.state_code.strip().upper() if profile.state_code else None
    occ_hints = _OCCUPATION_CATEGORY_HINTS.get(profile.occupation or "", ())

    recommendations: list[dict[str, Any]] = []
    excluded_schemes: list[dict[str, Any]] = []
    excluded_count = 0
    profile_conflicts = _detect_profile_conflicts(profile)

    for scheme in schemes:
        result = engine.evaluate(scheme, applicant)
        outcome_val = result.outcome.value
        gov_level = str(
            scheme.government_level.value
            if hasattr(scheme.government_level, "value")
            else scheme.government_level
        )
        if outcome_val == EligibilityOutcome.NOT_ELIGIBLE.value:
            excluded_count += 1
            excluded_schemes.append(
                {
                    "slug": scheme.slug,
                    "name": scheme.name,
                    "reason": result.summary,
                }
            )
            continue

        # Relevance score for ordering within the same outcome band
        score = _OUTCOME_RANK.get(outcome_val, 0) * 100
        reasons: list[str] = []

        if normalized_state and gov_level == "STATE":
            if scheme.state_code and scheme.state_code.upper() == normalized_state:
                score += 40
                reasons.append(f"Matches your state ({normalized_state}).")
            else:
                # Skip unrelated other-state schemes when user explicitly chose a state
                excluded_count += 1
                excluded_schemes.append(
                    {
                        "slug": scheme.slug,
                        "name": scheme.name,
                        "reason": f"State scheme restricted to {scheme.state_code}, not {normalized_state}.",
                    }
                )
                continue
        elif gov_level == "CENTRAL":
            score += 10

        cat_slug = (scheme.category.slug if scheme.category else "").lower()
        scheme_text = f"{scheme.slug} {cat_slug}".lower()
        if occ_hints and any(hint in scheme_text for hint in occ_hints):
            score += 25
            reasons.append(f"Relevant to your selected occupation ({profile.occupation}).")

        if (profile.occupation == "student" or profile.is_student is True) and any(
            k in scheme_text for k in ("scholarship", "education", "talliki")
        ):
            score += 35
            reasons.append("Relevant to student / education support.")
        if profile.education_level in {"iti_polytechnic", "undergraduate", "postgraduate", "phd"} and "post-matric" in scheme_text:
            score += 25
        if profile.education_level == "school" and "talliki" in scheme_text:
            score += 25
        if (profile.occupation == "farmer" or profile.is_farmer is True) and any(
            k in scheme_text for k in ("kisan", "annadata", "farmer")
        ):
            score += 35
            reasons.append("Targeted agricultural / farmer welfare scheme.")
        if profile.occupation == "senior_citizen" and any(k in scheme_text for k in ("senior", "pension", "bharosa")):
            score += 35
        if profile.has_disability is True and any(k in scheme_text for k in ("bharosa", "pension", "scholarship")):
            score += 30
            reasons.append("May include disability-specific pension or welfare provisions (confirm G.O.).")
        if profile.is_rural is True and any(k in scheme_text for k in ("mgnrega", "kisan", "annadata")):
            score += 20
        if profile.housing_type == "owned_pucca" and "surya" in scheme_text:
            score += 20
            reasons.append("Owned house may qualify for rooftop solar installation.")
        if profile.housing_type == "kutcha_or_homeless" and any(k in scheme_text for k in ("housing", "ujjwala", "epds")):
            score += 15
        if profile.gender == "female" and any(k in scheme_text for k in ("stree", "woman", "ujjwala", "deepam", "sukanya", "talliki")):
            score += 20
            reasons.append("Includes targeted women/girl-child welfare benefits.")
        if profile.has_girl_child is True and "sukanya" in scheme_text:
            score += 35
            reasons.append("Matches girl-child savings eligibility criteria.")
        if profile.caste_category in {"SC", "ST", "BC", "EBC", "MINORITY", "KAPU"} and "scholarship" in scheme_text:
            score += 15
            reasons.append("Verify social-category sub-scheme coverage on official guidelines.")

        passed_count = sum(1 for r in result.rule_results if r.status == RuleEvaluationStatus.PASSED)
        failed_count = sum(1 for r in result.rule_results if r.status == RuleEvaluationStatus.FAILED)
        missing_count = sum(1 for r in result.rule_results if r.status == RuleEvaluationStatus.MISSING_DATA)

        if outcome_val == EligibilityOutcome.ELIGIBLE.value:
            reasons.append("All evaluated verified rules passed for the supplied profile.")
        elif outcome_val == EligibilityOutcome.POTENTIALLY_ELIGIBLE.value:
            reasons.append("Supplied criteria align; additional unverified/NEEDS_REVIEW rules require confirmation.")
        elif outcome_val == EligibilityOutcome.INSUFFICIENT_INFORMATION.value:
            reasons.append(
                f"Complete {len(result.missing_fields)} remaining field(s) in the eligibility checker to finish assessment."
            )
        elif outcome_val == EligibilityOutcome.MANUAL_REVIEW.value:
            reasons.append("Official rules require manual review or verification.")

        freshest_access = max((s.accessed_at for s in scheme.sources), default=None)
        freshness_status = compute_source_freshness(freshest_access)[1] if freshest_access else "UNKNOWN"
        app_proc = get_official_application_process(scheme)

        recommendations.append(
            {
                "slug": scheme.slug,
                "name": scheme.name,
                "category_slug": scheme.category.slug if scheme.category else "",
                "government_level": gov_level,
                "state_code": scheme.state_code,
                "verification_status": str(
                    scheme.verification_status.value
                    if hasattr(scheme.verification_status, "value")
                    else scheme.verification_status
                ),
                "outcome": outcome_val,
                "is_definitive": result.is_definitive,
                "relevance_score": score,
                "summary": result.summary,
                "reasons": reasons,
                "benefit_summary": scheme.benefit_summary,
                "application_process": app_proc.model_dump(mode="json") if app_proc else None,
                "application_url": scheme.application_url or scheme.official_url,
                "missing_fields": list(result.missing_fields),
                "passed_rules_count": passed_count,
                "failed_rules_count": failed_count,
                "missing_rules_count": missing_count,
                "required_documents_count": len(scheme.required_documents),
                "verified_rules_count": result.verified_rules_count,
                "unverified_rules_count": result.unverified_rules_count,
                "last_verified_at": scheme.last_verified_at.isoformat() if scheme.last_verified_at else None,
                "source_freshness": freshness_status,
                "official_url": scheme.official_url,
                "checker_path": f"/schemes/{scheme.slug}",
            }
        )

    recommendations.sort(key=lambda item: (-item["relevance_score"], item["slug"]))

    return {
        "total_evaluated": len(schemes),
        "recommended_count": len(recommendations),
        "excluded_count": excluded_count,
        "profile_fields_mapped": sorted(applicant_fields.keys()),
        "profile_conflicts": profile_conflicts,
        "recommendations": recommendations,
        "excluded_schemes": excluded_schemes[:10],
        "disclaimer": _NON_GUARANTEE_DISCLAIMER,
    }
