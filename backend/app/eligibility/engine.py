from typing import Any

from sqlalchemy.orm import Session

from app.eligibility.enums import EligibilityOutcome, RuleEvaluationStatus
from app.eligibility.evaluator import _extract_clause_fields, evaluate_rule
from app.eligibility.explanations import (
    NON_GUARANTEE_DISCLAIMER,
    build_rule_explanation,
    build_summary,
    pick_localized_text,
)
from app.eligibility.loader import (
    get_required_fields,
    load_scheme_by_slug,
    load_scheme_from_orm,
    load_scheme_from_seed,
    validate_scheme_config,
)
from app.eligibility.schemas import (
    ApplicantData,
    EligibilityEvaluationResult,
    LoadedScheme,
    RuleEvaluationResult,
    SourceReference,
)
from app.eligibility.validator import detect_conflicts, validate_applicant
from app.eligibility.verification import (
    can_scheme_produce_definitive_decision,
    can_scheme_produce_eligible,
    get_scheme_manual_review_reason,
    is_rule_verified,
)
from app.models import ReviewStatus, Scheme
from app.schemas.seed import SchemeSeed


def _normalize_scheme(scheme: LoadedScheme | Scheme | SchemeSeed) -> LoadedScheme:
    if isinstance(scheme, LoadedScheme):
        validate_scheme_config(scheme)
        return scheme
    if isinstance(scheme, SchemeSeed):
        return load_scheme_from_seed(scheme)
    if isinstance(scheme, Scheme):
        return load_scheme_from_orm(scheme)
    raise TypeError(f"Unsupported scheme type: {type(scheme).__name__}")


def _collect_sources(
    scheme: LoadedScheme,
    rule_results: list[RuleEvaluationResult],
) -> list[SourceReference]:
    seen: set[str] = set()
    ordered: list[SourceReference] = []
    for src in scheme.sources:
        if src.source_key not in seen:
            seen.add(src.source_key)
            ordered.append(src)
    for rr in rule_results:
        if rr.source.source_key not in seen:
            seen.add(rr.source.source_key)
            ordered.append(rr.source)
    return ordered


def is_rule_verified_result(result: RuleEvaluationResult) -> bool:
    return (
        result.review_status == ReviewStatus.VERIFIED
        and result.status != RuleEvaluationStatus.UNVERIFIED_RULE
    )


def _determine_outcome(
    loaded_scheme: LoadedScheme,
    manual_reason: str | None,
    has_relevant_conflicts: bool,
    rule_results: list[RuleEvaluationResult],
    verified_count: int,
    unverified_count: int,
) -> EligibilityOutcome:
    if (
        manual_reason is not None
        or not can_scheme_produce_definitive_decision(loaded_scheme)
        or has_relevant_conflicts
    ):
        return EligibilityOutcome.MANUAL_REVIEW

    verified_results = [r for r in rule_results if is_rule_verified_result(r)]
    mandatory_verified = [r for r in verified_results if r.is_mandatory]
    optional_verified = [r for r in verified_results if not r.is_mandatory]

    if any(r.status == RuleEvaluationStatus.INVALID_DATA for r in verified_results):
        return EligibilityOutcome.MANUAL_REVIEW

    if any(r.status == RuleEvaluationStatus.FAILED for r in mandatory_verified):
        return EligibilityOutcome.NOT_ELIGIBLE

    if any(r.status == RuleEvaluationStatus.MANUAL_REVIEW for r in verified_results):
        return EligibilityOutcome.MANUAL_REVIEW

    if any(r.status == RuleEvaluationStatus.MISSING_DATA for r in mandatory_verified):
        return EligibilityOutcome.INSUFFICIENT_INFORMATION

    if verified_count == 0:
        return EligibilityOutcome.MANUAL_REVIEW

    if len(mandatory_verified) == 0:
        any_optional_passed = any(r.status == RuleEvaluationStatus.PASSED for r in optional_verified)
        any_optional_missing = any(r.status == RuleEvaluationStatus.MISSING_DATA for r in optional_verified)
        if any_optional_passed:
            if any_optional_missing or unverified_count > 0 or not can_scheme_produce_eligible(loaded_scheme):
                return EligibilityOutcome.POTENTIALLY_ELIGIBLE
            return EligibilityOutcome.ELIGIBLE
        if any_optional_missing:
            return EligibilityOutcome.INSUFFICIENT_INFORMATION
        return EligibilityOutcome.MANUAL_REVIEW

    optional_missing = any(r.status == RuleEvaluationStatus.MISSING_DATA for r in optional_verified)
    if unverified_count > 0 or not can_scheme_produce_eligible(loaded_scheme) or optional_missing:
        return EligibilityOutcome.POTENTIALLY_ELIGIBLE

    return EligibilityOutcome.ELIGIBLE


class EligibilityEngine:
    """Deterministic, source-backed government scheme eligibility evaluation engine."""

    def evaluate(
        self,
        scheme: LoadedScheme | Scheme | SchemeSeed,
        applicant: ApplicantData | dict[str, Any],
    ) -> EligibilityEvaluationResult:
        loaded_scheme = _normalize_scheme(scheme)
        validated_applicant = validate_applicant(applicant)
        all_conflicts = detect_conflicts(validated_applicant)
        scheme_fields: set[str] = set()
        for r in loaded_scheme.eligibility_rules:
            if r.operator == "CUSTOM" and isinstance(r.rule_value, dict) and (
                "all_of" in r.rule_value or "any_of" in r.rule_value
            ):
                scheme_fields.update(_extract_clause_fields(r.rule_value))
            else:
                scheme_fields.add(r.field_name)
        relevant_conflicts = [c for c in all_conflicts if any(f in scheme_fields for f in c.fields)]
        unrelated_conflicts_count = len(all_conflicts) - len(relevant_conflicts)
        conflicted_fields = {field for conflict in relevant_conflicts for field in conflict.fields}

        required_fields = get_required_fields(loaded_scheme, verified_only=True)
        language = validated_applicant.language

        rule_results: list[RuleEvaluationResult] = []
        missing_fields: list[str] = []
        missing_seen: set[str] = set()
        verified_count = 0
        unverified_count = 0

        for rule in loaded_scheme.eligibility_rules:
            if is_rule_verified(rule):
                verified_count += 1
            else:
                unverified_count += 1

            status, applicant_val, note = evaluate_rule(rule, validated_applicant, conflicted_fields)
            if (
                is_rule_verified(rule)
                and rule.is_mandatory
                and status == RuleEvaluationStatus.MISSING_DATA
            ):
                candidate_fields = (
                    [
                        fn
                        for fn in _extract_clause_fields(rule.rule_value)
                        if fn not in validated_applicant.fields
                        or validated_applicant.fields.get(fn) is None
                        or (
                            isinstance(validated_applicant.fields.get(fn), str)
                            and not str(validated_applicant.fields.get(fn)).strip()
                        )
                    ]
                    if (
                        rule.operator == "CUSTOM"
                        and isinstance(rule.rule_value, dict)
                        and ("all_of" in rule.rule_value or "any_of" in rule.rule_value)
                    )
                    else [rule.field_name]
                )
                for fn in candidate_fields or [rule.field_name]:
                    if fn not in missing_seen:
                        missing_seen.add(fn)
                        missing_fields.append(fn)

            explanation = build_rule_explanation(
                rule=rule,
                status=status,
                applicant_value=applicant_val,
                detail_note=note,
                language=language,
            )
            rule_results.append(
                RuleEvaluationResult(
                    rule_key=rule.rule_key,
                    field_name=rule.field_name,
                    operator=rule.operator,
                    is_mandatory=rule.is_mandatory,
                    is_exclusion=rule.is_exclusion,
                    review_status=rule.review_status,
                    status=status,
                    applicant_value=applicant_val,
                    explanation=explanation,
                    source_excerpt=rule.source_excerpt,
                    source=rule.source,
                )
            )

        manual_reason = get_scheme_manual_review_reason(loaded_scheme)
        outcome = _determine_outcome(
            loaded_scheme=loaded_scheme,
            manual_reason=manual_reason,
            has_relevant_conflicts=bool(relevant_conflicts),
            rule_results=rule_results,
            verified_count=verified_count,
            unverified_count=unverified_count,
        )
        is_definitive = outcome in {
            EligibilityOutcome.ELIGIBLE,
            EligibilityOutcome.NOT_ELIGIBLE,
        }

        verified_results = [r for r in rule_results if is_rule_verified_result(r)]
        mandatory_passed_count = sum(
            1 for r in verified_results if r.is_mandatory and r.status == RuleEvaluationStatus.PASSED
        )
        optional_failed_count = sum(
            1 for r in verified_results if not r.is_mandatory and r.status == RuleEvaluationStatus.FAILED
        )
        optional_missing_count = sum(
            1 for r in verified_results if not r.is_mandatory and r.status == RuleEvaluationStatus.MISSING_DATA
        )

        summary = build_summary(
            scheme=loaded_scheme,
            outcome=outcome,
            missing_fields=missing_fields,
            relevant_conflicts=relevant_conflicts,
            unrelated_conflicts_count=unrelated_conflicts_count,
            verified_count=verified_count,
            unverified_count=unverified_count,
            mandatory_passed_count=mandatory_passed_count,
            optional_failed_count=optional_failed_count,
            optional_missing_count=optional_missing_count,
            manual_reason=manual_reason,
            language=language,
        )

        return EligibilityEvaluationResult(
            scheme_slug=loaded_scheme.slug,
            scheme_name=pick_localized_text(loaded_scheme.name, language) or loaded_scheme.slug,
            government_level=loaded_scheme.government_level,
            state_code=loaded_scheme.state_code,
            scheme_verification_status=loaded_scheme.verification_status,
            last_verified_at=loaded_scheme.last_verified_at,
            official_url=loaded_scheme.official_url,
            outcome=outcome,
            is_definitive=is_definitive,
            summary=summary,
            disclaimer=NON_GUARANTEE_DISCLAIMER,
            required_fields=required_fields,
            missing_fields=missing_fields,
            conflicts=all_conflicts,
            rule_results=rule_results,
            verified_rules_count=verified_count,
            unverified_rules_count=unverified_count,
            sources=_collect_sources(loaded_scheme, rule_results),
        )

    def evaluate_from_session(
        self,
        session: Session,
        scheme_slug: str,
        applicant: ApplicantData | dict[str, Any],
    ) -> EligibilityEvaluationResult:
        loaded_scheme = load_scheme_by_slug(session, scheme_slug)
        return self.evaluate(loaded_scheme, applicant)


def evaluate_eligibility(
    scheme: LoadedScheme | Scheme | SchemeSeed,
    applicant: ApplicantData | dict[str, Any],
) -> EligibilityEvaluationResult:
    """Functional shortcut around EligibilityEngine().evaluate()."""
    return EligibilityEngine().evaluate(scheme, applicant)
