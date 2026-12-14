import re
from typing import Any

from app.eligibility.enums import EligibilityOutcome, RuleEvaluationStatus
from app.eligibility.schemas import DataConflict, LoadedRule, LoadedScheme
from app.eligibility.validator import is_number
from app.models.enums import VerificationStatus

NON_GUARANTEE_DISCLAIMER = (
    "Informational deterministic assessment based on officially cited scheme rules. "
    "This result does not constitute official government approval or guarantee benefit disbursement; "
    "final verification and sanction rest solely with the administering government authority."
)

_STATUS_LABELS = {
    RuleEvaluationStatus.PASSED: "PASSED",
    RuleEvaluationStatus.FAILED: "FAILED",
    RuleEvaluationStatus.MISSING_DATA: "MISSING DATA",
    RuleEvaluationStatus.UNVERIFIED_RULE: "UNVERIFIED RULE (NOT APPLIED)",
    RuleEvaluationStatus.INVALID_DATA: "INVALID DATA",
    RuleEvaluationStatus.CONFLICTING_DATA: "CONFLICTING DATA",
    RuleEvaluationStatus.MANUAL_REVIEW: "MANUAL REVIEW REQUIRED",
}

_SENSITIVE_FIELD_TOKENS = (
    "aadhaar",
    "pan",
    "bank",
    "account",
    "mobile",
    "phone",
    "email",
    "address",
    "password",
    "secret",
    "token",
    "ration",
    "income",
    "pension",
    "salary",
    "dob",
    "birth",
)
_CONTROL_CHARS_RE = re.compile(r"[\x00-\x1f\x7f]")


def pick_localized_text(text_map: dict[str, Any], language: str = "en") -> str:
    """Select localized text in requested language, falling back safely to English."""
    preferred = text_map.get(language)
    if isinstance(preferred, str) and preferred.strip():
        return preferred.strip()
    english = text_map.get("en")
    if isinstance(english, str) and english.strip():
        return english.strip()
    return ""


def _sanitize_scalar(value: Any, max_len: int = 40) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if is_number(value):
        return str(value)
    if isinstance(value, str):
        cleaned = _CONTROL_CHARS_RE.sub("", value)
        collapsed = " ".join(cleaned.split())
        if len(collapsed) > max_len:
            return f"{collapsed[:max_len]}..."
        return collapsed
    return f"<{type(value).__name__}>"


def sanitize_for_explanation(field_name: str, value: Any, max_len: int = 40) -> str:
    """Mask sensitive values and sanitize/truncate user-controlled text for explanations."""
    lowered = field_name.lower()
    if any(tok in lowered for tok in _SENSITIVE_FIELD_TOKENS) and not isinstance(value, bool):
        return "[redacted]"
    if isinstance(value, (list, tuple, set)):
        items = list(value)
        rendered = [_sanitize_scalar(item, max_len=max_len) for item in items[:3]]
        suffix = f", ... (+{len(items) - 3} more)" if len(items) > 3 else ""
        return f"[{', '.join(rendered)}{suffix}]"
    return _sanitize_scalar(value, max_len=max_len)


def build_rule_explanation(
    rule: LoadedRule,
    status: RuleEvaluationStatus,
    applicant_value: Any | None,
    detail_note: str | None,
    language: str = "en",
) -> str:
    """Produce a clear, safe, source-cited explanation for a single evaluated rule."""
    desc = pick_localized_text(rule.description, language)
    status_label = _STATUS_LABELS[status]
    parts = [f"[{status_label}] {desc}"]
    if detail_note:
        parts.append(detail_note)
    if applicant_value is not None and status not in (
        RuleEvaluationStatus.MISSING_DATA,
        RuleEvaluationStatus.UNVERIFIED_RULE,
    ):
        safe_val = sanitize_for_explanation(rule.field_name, applicant_value)
        parts.append(f"Provided '{rule.field_name}': {safe_val}.")
    parts.append(f"Source: {rule.source.title} ({rule.source.url}).")
    return " ".join(parts)


def build_summary(
    scheme: LoadedScheme,
    outcome: EligibilityOutcome,
    missing_fields: list[str],
    relevant_conflicts: list[DataConflict],
    unrelated_conflicts_count: int,
    verified_count: int,
    unverified_count: int,
    mandatory_passed_count: int,
    optional_failed_count: int,
    optional_missing_count: int,
    manual_reason: str | None,
    language: str = "en",
) -> str:
    """Build a transparent, factually accurate summary distinguishing mandatory, optional, and unverified rules."""
    scheme_name = pick_localized_text(scheme.name, language) or scheme.slug

    if outcome == EligibilityOutcome.ELIGIBLE:
        if optional_failed_count > 0:
            text = (
                f"Applicant satisfies all {mandatory_passed_count} verified mandatory eligibility rule(s) "
                f"for {scheme_name} ({optional_failed_count} optional rule(s) were not met)."
            )
        else:
            text = (
                f"Applicant satisfies all {verified_count} verified eligibility rule(s) for {scheme_name}. "
                "No exclusions or blocking conflicts were detected."
            )
    elif outcome == EligibilityOutcome.NOT_ELIGIBLE:
        text = (
            f"Applicant does not qualify for {scheme_name} based on verified mandatory eligibility rule(s) "
            f"({verified_count} verified, {unverified_count} unverified rule(s) excluded from decision)."
        )
    elif outcome == EligibilityOutcome.INSUFFICIENT_INFORMATION:
        missing_list = ", ".join(missing_fields) if missing_fields else "required fields"
        text = (
            f"Insufficient information to determine eligibility for {scheme_name}. "
            f"Missing required verified field(s): {missing_list}."
        )
    elif outcome == EligibilityOutcome.POTENTIALLY_ELIGIBLE:
        if unverified_count == 0 and scheme.verification_status == VerificationStatus.VERIFIED:
            text = (
                f"Applicant satisfies all {mandatory_passed_count} verified mandatory rule(s) for {scheme_name}, "
                f"but {optional_missing_count} optional verified rule(s) could not be evaluated due to missing information."
            )
        else:
            extra = (
                f" Additionally, {optional_missing_count} optional verified rule(s) are missing input."
                if optional_missing_count > 0
                else ""
            )
            text = (
                f"Applicant satisfies all {verified_count} currently verified rule(s) for {scheme_name}, "
                f"but {unverified_count} rule(s) remain unverified/NEEDS_REVIEW (scheme status: "
                f"{scheme.verification_status.value}). Definitive eligibility cannot be confirmed without "
                f"official rule verification.{extra}"
            )
    else:
        if manual_reason:
            text = f"Manual review required for {scheme_name}: {manual_reason}"
        elif relevant_conflicts:
            text = (
                f"Manual review required for {scheme_name}: {len(relevant_conflicts)} conflicting data issue(s) "
                "detected in scheme-relevant applicant fields."
            )
        else:
            text = (
                f"Manual review required for {scheme_name} due to invalid input, unverified exemption claims, "
                "unsupported rule logic, failing optional-only criteria, or absence of verified mandatory rules."
            )

    if unrelated_conflicts_count > 0 and outcome != EligibilityOutcome.MANUAL_REVIEW:
        text += (
            f" Note: {unrelated_conflicts_count} conflict(s) were detected in applicant fields "
            "unrelated to this scheme."
        )
    return text
