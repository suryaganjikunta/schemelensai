import math
from typing import Any

from pydantic import ValidationError

from app.eligibility.exceptions import ApplicantValidationError
from app.eligibility.schemas import ApplicantData, DataConflict

_NON_NEGATIVE_SUFFIXES = ("_inr", "_acres", "_sqft", "_percentage", "_pct")
_PERCENTAGE_SUFFIXES = ("_percentage", "_pct")
_NON_NEGATIVE_FIELDS = {"age"}

MAX_FIELDS = 100
MAX_EXEMPTIONS = 20
MAX_STRING_LENGTH = 500
MAX_LIST_ITEMS = 50
MAX_NESTING_DEPTH = 5


def is_number(value: Any) -> bool:
    """Return True for ints and floats, explicitly excluding booleans."""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _validate_value(value: Any, path: str, errors: list[str], depth: int = 0) -> None:
    if depth > MAX_NESTING_DEPTH:
        errors.append(f"{path} exceeds maximum nesting depth of {MAX_NESTING_DEPTH}.")
        return

    if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
        errors.append(f"{path} must be a finite number.")
        return

    if isinstance(value, str):
        if len(value) > MAX_STRING_LENGTH:
            errors.append(f"{path} exceeds maximum string length of {MAX_STRING_LENGTH}.")
        return

    if isinstance(value, (list, tuple, set)):
        if len(value) > MAX_LIST_ITEMS:
            errors.append(f"{path} exceeds maximum list length of {MAX_LIST_ITEMS}.")
            return
        for idx, item in enumerate(value):
            _validate_value(item, f"{path}[{idx}]", errors, depth + 1)
        return

    if isinstance(value, dict):
        if len(value) > MAX_LIST_ITEMS:
            errors.append(f"{path} exceeds maximum dict size of {MAX_LIST_ITEMS}.")
            return
        for k, v in value.items():
            if not isinstance(k, str) or not k.strip():
                errors.append(f"{path} contains a blank or non-string nested key.")
                continue
            if len(k) > MAX_STRING_LENGTH:
                errors.append(f"{path}.{k} exceeds maximum key length of {MAX_STRING_LENGTH}.")
            _validate_value(v, f"{path}.{k}", errors, depth + 1)


def _validate_field_map(mapping: dict[str, Any], label: str, errors: list[str]) -> None:
    if len(mapping) > MAX_FIELDS:
        errors.append(f"{label} exceeds maximum field count of {MAX_FIELDS}.")
        return

    for key, value in mapping.items():
        if not isinstance(key, str) or not key.strip():
            errors.append(f"{label} contains a blank or non-string field key.")
            continue
        if len(key) > MAX_STRING_LENGTH:
            errors.append(f"{label}.{key} exceeds maximum key length of {MAX_STRING_LENGTH}.")

        _validate_value(value, f"{label}.{key}", errors)

        if is_number(value) and not (isinstance(value, float) and (math.isnan(value) or math.isinf(value))):
            if key.endswith(_PERCENTAGE_SUFFIXES):
                if value < 0 or value > 100:
                    errors.append(f"{label}.{key} must be between 0 and 100.")
            elif (key in _NON_NEGATIVE_FIELDS or key.endswith(_NON_NEGATIVE_SUFFIXES)) and value < 0:
                errors.append(f"{label}.{key} cannot be negative.")


def _clean_exemptions(raw_items: list[str], label: str, errors: list[str]) -> list[str]:
    if len(raw_items) > MAX_EXEMPTIONS:
        errors.append(f"{label} exceeds maximum item count of {MAX_EXEMPTIONS}.")
        return []
    cleaned: list[str] = []
    for item in raw_items:
        stripped = item.strip()
        if len(stripped) > MAX_STRING_LENGTH:
            errors.append(f"{label} item exceeds maximum string length of {MAX_STRING_LENGTH}.")
        elif stripped:
            cleaned.append(stripped)
    return cleaned


def validate_applicant(applicant: ApplicantData | dict[str, Any]) -> ApplicantData:
    """Validate applicant structure, nesting safety, payload limits, and numeric constraints."""
    try:
        parsed = (
            applicant
            if isinstance(applicant, ApplicantData)
            else ApplicantData.model_validate(applicant)
        )
    except ValidationError as exc:
        messages = [f"{'.'.join(str(loc) for loc in err['loc'])}: {err['msg']}" for err in exc.errors()]
        raise ApplicantValidationError(messages) from exc

    errors: list[str] = []
    _validate_field_map(parsed.fields, "fields", errors)
    _validate_field_map(parsed.document_fields, "document_fields", errors)
    cleaned_exemptions = _clean_exemptions(parsed.exemptions, "exemptions", errors)
    cleaned_verified = _clean_exemptions(parsed.verified_exemptions, "verified_exemptions", errors)

    if errors:
        raise ApplicantValidationError(errors)

    updates: dict[str, Any] = {}
    if cleaned_exemptions != parsed.exemptions:
        updates["exemptions"] = cleaned_exemptions
    if cleaned_verified != parsed.verified_exemptions:
        updates["verified_exemptions"] = cleaned_verified
    return parsed.model_copy(update=updates) if updates else parsed


def _normalize_for_comparison(value: Any) -> tuple[str, Any]:
    if isinstance(value, bool):
        return ("bool", value)
    if is_number(value):
        return ("num", float(value))
    if isinstance(value, str):
        return ("str", value.strip().lower())
    if isinstance(value, list):
        return ("list", [_normalize_for_comparison(item) for item in value])
    return ("other", value)


def _is_present(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, str) and not value.strip():
        return False
    return True


def detect_conflicts(applicant: ApplicantData) -> list[DataConflict]:
    """Detect contradictions between declared fields and document values or across fields."""
    conflicts: list[DataConflict] = []
    fields = applicant.fields
    doc_fields = applicant.document_fields

    for key in sorted(set(fields) & set(doc_fields)):
        declared = fields[key]
        documented = doc_fields[key]
        if not (_is_present(declared) and _is_present(documented)):
            continue
        if _normalize_for_comparison(declared) != _normalize_for_comparison(documented):
            conflicts.append(
                DataConflict(
                    fields=[key],
                    reason=f"Declared value for '{key}' conflicts with document record.",
                    values={"declared": declared, "document": documented},
                )
            )

    state_code = fields.get("state_code")
    domicile_state = fields.get("domicile_state")
    if isinstance(state_code, str) and isinstance(domicile_state, str):
        if state_code.strip() and domicile_state.strip():
            if state_code.strip().lower() != domicile_state.strip().lower():
                conflicts.append(
                    DataConflict(
                        fields=["state_code", "domicile_state"],
                        reason="Applicant state_code and domicile_state do not match.",
                        values={"state_code": state_code, "domicile_state": domicile_state},
                    )
                )

    is_pensioner = fields.get("is_pensioner")
    monthly_pension = fields.get("monthly_pension_inr")
    if is_pensioner is False and is_number(monthly_pension) and monthly_pension > 0:
        conflicts.append(
            DataConflict(
                fields=["is_pensioner", "monthly_pension_inr"],
                reason="Applicant marked is_pensioner=False while reporting a positive monthly pension.",
                values={"is_pensioner": is_pensioner, "monthly_pension_inr": monthly_pension},
            )
        )

    has_land = fields.get("has_cultivable_land")
    is_landholding_farmer = fields.get("landholding_farmer_family")
    if has_land is False and is_landholding_farmer is True:
        conflicts.append(
            DataConflict(
                fields=["has_cultivable_land", "landholding_farmer_family"],
                reason="Applicant reported has_cultivable_land=False and landholding_farmer_family=True.",
                values={
                    "has_cultivable_land": has_land,
                    "landholding_farmer_family": is_landholding_farmer,
                },
            )
        )

    is_student = fields.get("is_student")
    attendance = fields.get("attendance_percentage")
    if is_student is False and is_number(attendance) and attendance > 0:
        conflicts.append(
            DataConflict(
                fields=["is_student", "attendance_percentage"],
                reason="Applicant marked is_student=False while reporting positive attendance_percentage.",
                values={"is_student": is_student, "attendance_percentage": attendance},
            )
        )

    tax_payer = fields.get("is_income_tax_payer")
    paid_tax = fields.get("paid_income_tax_last_ay")
    if isinstance(tax_payer, bool) and isinstance(paid_tax, bool) and tax_payer != paid_tax:
        conflicts.append(
            DataConflict(
                fields=["is_income_tax_payer", "paid_income_tax_last_ay"],
                reason="Conflicting income-tax payer flags provided.",
                values={
                    "is_income_tax_payer": tax_payer,
                    "paid_income_tax_last_ay": paid_tax,
                },
            )
        )

    return conflicts
