import re
from typing import Any

from app.eligibility.enums import RuleEvaluationStatus
from app.eligibility.schemas import ApplicantData, LoadedRule
from app.eligibility.validator import is_number
from app.eligibility.verification import is_rule_verified
from app.models.enums import RuleOperator

_INCLUSION_EQ_KEYS = ("required", "value", "state_code", "quota", "expected")
_EXCLUSION_EQ_KEYS = ("excluded_if", "value", "expected", "required")
_NUMERIC_KEYS = ("amount_inr", "percent", "sqft", "years", "value", "threshold", "limit", "min", "max")
_COLLECTION_KEYS = ("allowed", "values", "professions", "items", "in")
_METADATA_KEYS = {"family_definition", "includes", "exempt_categories", "exempt_vehicles", "note"}
_VERIFIED_DOC_EXEMPTION_KEYS = ("exempt_category", "employment_category", "vehicle_type")
_PAREN_ABBR_RE = re.compile(r"\(([A-Za-z0-9\-/]+)\)")


def _is_missing_value(raw_val: Any) -> bool:
    if raw_val is None:
        return True
    if isinstance(raw_val, str) and not raw_val.strip():
        return True
    if isinstance(raw_val, (list, tuple, set, dict)) and len(raw_val) == 0:
        return True
    return False


def _validate_rule_keys(
    rule_value: dict[str, Any],
    allowed_target_keys: tuple[str, ...],
    *,
    require_single_target: bool = True,
) -> tuple[str | None, Any]:
    """Ensure rule_value contains no unrecognized constraint keys and unambiguous targets."""
    allowed_set = set(allowed_target_keys) | _METADATA_KEYS
    unknown_keys = sorted(k for k in rule_value if k not in allowed_set)
    if unknown_keys:
        return f"unsupported or compound constraint key(s): {', '.join(unknown_keys)}", None

    present_targets = [k for k in allowed_target_keys if k in rule_value]
    if require_single_target:
        if len(present_targets) == 0:
            return "missing target value in rule_value", None
        if len(present_targets) > 1:
            return f"ambiguous target keys: {', '.join(present_targets)}", None
        return None, rule_value[present_targets[0]]

    return None, None


def _normalize_exemption_tokens(label: str) -> set[str]:
    cleaned = label.strip().lower()
    if not cleaned:
        return set()
    tokens = {cleaned}
    if "(" in cleaned:
        base = cleaned.split("(", 1)[0].strip()
        if base:
            tokens.add(base)
    for match in _PAREN_ABBR_RE.findall(label):
        if match.isupper() or any(ch.isdigit() for ch in match):
            tokens.add(match.lower())
    return tokens


def _matches_exemption(rule_value: dict[str, Any], candidate_exemptions: list[str]) -> str | None:
    if not candidate_exemptions:
        return None
    rule_exemptions: list[str] = []
    for key in ("exempt_categories", "exempt_vehicles"):
        raw = rule_value.get(key)
        if isinstance(raw, list):
            rule_exemptions.extend(str(item) for item in raw if isinstance(item, str))
    if not rule_exemptions:
        return None

    candidate_norm = {item.strip().lower(): item for item in candidate_exemptions if item.strip()}
    for rule_ex in rule_exemptions:
        rule_tokens = _normalize_exemption_tokens(rule_ex)
        for cand_norm, cand_original in candidate_norm.items():
            if cand_norm in rule_tokens:
                return cand_original
    return None


def _verified_exemption_candidates(applicant: ApplicantData) -> list[str]:
    candidates = list(applicant.verified_exemptions)
    for key in _VERIFIED_DOC_EXEMPTION_KEYS:
        val = applicant.document_fields.get(key)
        if isinstance(val, str) and val.strip():
            candidates.append(val.strip())
    return candidates


def _format_exemptions_hint(rule_value: dict[str, Any]) -> str:
    hints: list[str] = []
    for key in ("exempt_categories", "exempt_vehicles"):
        raw = rule_value.get(key)
        if isinstance(raw, list) and raw:
            hints.extend(str(item) for item in raw)
    if not hints:
        return ""
    return f" (Statutory exemptions if applicable and verified: {', '.join(hints)})"


def _evaluate_eq(raw_val: Any, target: Any) -> tuple[bool | None, str | None]:
    if isinstance(target, bool):
        if not isinstance(raw_val, bool):
            return None, f"Expected a boolean value, got {type(raw_val).__name__}."
        return raw_val is target, None
    if is_number(target):
        if not is_number(raw_val):
            return None, f"Expected a numeric value, got {type(raw_val).__name__}."
        return float(raw_val) == float(target), None
    if isinstance(target, str):
        if not isinstance(raw_val, str):
            return None, f"Expected a string value, got {type(raw_val).__name__}."
        return raw_val.strip().lower() == target.strip().lower(), None
    return None, "Unsupported rule target type."


def _evaluate_numeric_cmp(
    op: RuleOperator,
    raw_val: Any,
    threshold: Any,
) -> tuple[bool | None, str | None]:
    if not is_number(threshold):
        return None, "Rule numeric threshold is missing or invalid."
    if not is_number(raw_val):
        return None, f"Expected a numeric value for '{op.value}', got {type(raw_val).__name__}."
    left = float(raw_val)
    right = float(threshold)
    if op == RuleOperator.LT:
        return left < right, None
    if op == RuleOperator.LTE:
        return left <= right, None
    if op == RuleOperator.GT:
        return left > right, None
    return left >= right, None


def _evaluate_between(raw_val: Any, rule_value: dict[str, Any]) -> tuple[str, bool | None, str | None]:
    key_err, _ = _validate_rule_keys(
        rule_value,
        ("min", "max", "inclusive"),
        require_single_target=False,
    )
    if key_err is not None:
        return "MANUAL_REVIEW", None, f"Rule BETWEEN configuration error: {key_err}."
    low = rule_value.get("min")
    high = rule_value.get("max")
    inclusive = rule_value.get("inclusive", True)
    if not isinstance(inclusive, bool):
        return "MANUAL_REVIEW", None, "Rule BETWEEN 'inclusive' flag must be a boolean."
    if not (is_number(low) and is_number(high)) or float(low) > float(high):
        return "MANUAL_REVIEW", None, "Rule BETWEEN bounds ('min'/'max') are missing or invalid."
    if not is_number(raw_val):
        return "INVALID_DATA", None, f"Expected a numeric value for BETWEEN, got {type(raw_val).__name__}."
    val = float(raw_val)
    if inclusive:
        return "OK", float(low) <= val <= float(high), None
    return "OK", float(low) < val < float(high), None


def _evaluate_collection(
    op: RuleOperator,
    raw_val: Any,
    allowed_items: list[Any],
    is_exclusion: bool,
) -> tuple[str, bool | None, str | None]:
    allowed_norm = {
        str(item).strip().lower()
        for item in allowed_items
        if (isinstance(item, str) and item.strip()) or is_number(item)
    }
    if not allowed_norm:
        return "MANUAL_REVIEW", None, "Rule collection contains no valid string or numeric values."

    if is_exclusion and op == RuleOperator.IN and raw_val is False:
        return "OK", False, None

    if isinstance(raw_val, str):
        in_set = raw_val.strip().lower() in allowed_norm
        return "OK", (in_set if op == RuleOperator.IN else not in_set), None

    if isinstance(raw_val, (list, tuple, set)):
        items = list(raw_val)
        if not all(isinstance(item, str) for item in items):
            return "INVALID_DATA", None, "Collection input must contain string values."
        norm_items = [item.strip().lower() for item in items if item.strip()]
        if not norm_items:
            return "MISSING_DATA", None, "Collection input contains no non-empty values."
        if op == RuleOperator.IN:
            if is_exclusion:
                return "OK", any(item in allowed_norm for item in norm_items), None
            return "OK", all(item in allowed_norm for item in norm_items), None
        return "OK", all(item not in allowed_norm for item in norm_items), None

    return "INVALID_DATA", None, f"Expected a string or list for '{op.value}', got {type(raw_val).__name__}."


_MAX_COMPOUND_DEPTH = 3


def _extract_clause_fields(rule_value: dict[str, Any], *, depth: int = 0) -> list[str]:
    """Return ordered unique field names referenced inside compound all_of/any_of clauses."""
    if depth > _MAX_COMPOUND_DEPTH or not isinstance(rule_value, dict):
        return []
    found: list[str] = []
    seen: set[str] = set()
    for key in ("all_of", "any_of"):
        clauses = rule_value.get(key)
        if not isinstance(clauses, list):
            continue
        for clause in clauses:
            if not isinstance(clause, dict):
                continue
            sub_val = clause.get("rule_value")
            if isinstance(sub_val, dict) and ("all_of" in sub_val or "any_of" in sub_val):
                for nested in _extract_clause_fields(sub_val, depth=depth + 1):
                    if nested not in seen:
                        seen.add(nested)
                        found.append(nested)
            else:
                fname = clause.get("field_name")
                if isinstance(fname, str) and fname.strip() and fname not in seen:
                    seen.add(fname)
                    found.append(fname)
    return found


def _evaluate_compound_rule(
    rule: LoadedRule,
    applicant: ApplicantData,
    conflicted_fields: set[str],
    *,
    depth: int = 0,
) -> tuple[RuleEvaluationStatus, Any | None, str | None]:
    """Deterministically evaluate bounded recursive all_of (AND) / any_of (OR) rule clauses."""
    if depth > _MAX_COMPOUND_DEPTH:
        return (
            RuleEvaluationStatus.MANUAL_REVIEW,
            None,
            f"Rule '{rule.rule_key}' exceeds maximum compound nesting depth.",
        )

    rv = rule.rule_value
    has_all = "all_of" in rv
    has_any = "any_of" in rv
    if has_all == has_any:
        return (
            RuleEvaluationStatus.MANUAL_REVIEW,
            None,
            f"Rule '{rule.rule_key}' must specify exactly one of 'all_of' or 'any_of'.",
        )

    combiner = "all_of" if has_all else "any_of"
    allowed_keys = {combiner} | _METADATA_KEYS
    unknown_keys = sorted(k for k in rv if k not in allowed_keys)
    if unknown_keys:
        return (
            RuleEvaluationStatus.MANUAL_REVIEW,
            None,
            f"Rule '{rule.rule_key}' has unsupported compound key(s): {', '.join(unknown_keys)}.",
        )

    raw_clauses = rv.get(combiner)
    if not isinstance(raw_clauses, list) or len(raw_clauses) == 0:
        return (
            RuleEvaluationStatus.MANUAL_REVIEW,
            None,
            f"Rule '{rule.rule_key}' '{combiner}' clause list must be non-empty.",
        )

    sub_statuses: list[RuleEvaluationStatus] = []
    sub_notes: list[str] = []
    missing_clause_fields: list[str] = []

    for idx, raw_clause in enumerate(raw_clauses):
        if not isinstance(raw_clause, dict):
            return (
                RuleEvaluationStatus.MANUAL_REVIEW,
                None,
                f"Rule '{rule.rule_key}' clause #{idx + 1} must be an object.",
            )
        sub_op = raw_clause.get("operator")
        sub_rule_val = raw_clause.get("rule_value")
        sub_field = raw_clause.get("field_name") or f"{rule.field_name}_{idx + 1}"
        sub_excl = bool(raw_clause.get("is_exclusion", False))
        if not isinstance(sub_op, str) or not isinstance(sub_rule_val, dict):
            return (
                RuleEvaluationStatus.MANUAL_REVIEW,
                None,
                f"Rule '{rule.rule_key}' clause #{idx + 1} is missing 'operator' or 'rule_value'.",
            )
        if not isinstance(sub_field, str) or not sub_field.strip():
            return (
                RuleEvaluationStatus.MANUAL_REVIEW,
                None,
                f"Rule '{rule.rule_key}' clause #{idx + 1} has an invalid 'field_name'.",
            )

        sub_rule = LoadedRule(
            rule_key=f"{rule.rule_key}[{idx}]",
            field_name=sub_field,
            operator=sub_op,
            rule_value=sub_rule_val,
            description=rule.description,
            is_mandatory=rule.is_mandatory,
            is_exclusion=sub_excl,
            review_status=rule.review_status,
            source_excerpt=rule.source_excerpt,
            source=rule.source,
        )
        if sub_op == RuleOperator.CUSTOM.value and (
            "all_of" in sub_rule_val or "any_of" in sub_rule_val
        ):
            st, _, note = _evaluate_compound_rule(
                sub_rule, applicant, conflicted_fields, depth=depth + 1
            )
        else:
            st, _, note = evaluate_rule(sub_rule, applicant, conflicted_fields)
        sub_statuses.append(st)
        sub_notes.append(f"{sub_field}: {st.value}")
        if st == RuleEvaluationStatus.MISSING_DATA and sub_field not in missing_clause_fields:
            missing_clause_fields.append(sub_field)

    def _priority_unresolved(statuses: list[RuleEvaluationStatus]) -> RuleEvaluationStatus:
        for candidate in (
            RuleEvaluationStatus.CONFLICTING_DATA,
            RuleEvaluationStatus.INVALID_DATA,
            RuleEvaluationStatus.MANUAL_REVIEW,
            RuleEvaluationStatus.MISSING_DATA,
        ):
            if candidate in statuses:
                return candidate
        return RuleEvaluationStatus.MANUAL_REVIEW

    matched: bool | None = None
    unresolved_status: RuleEvaluationStatus | None = None

    if combiner == "all_of":
        if all(st == RuleEvaluationStatus.PASSED for st in sub_statuses):
            matched = True
        elif any(st == RuleEvaluationStatus.FAILED for st in sub_statuses):
            matched = False
        else:
            unresolved_status = _priority_unresolved(sub_statuses)
    else:
        if any(st == RuleEvaluationStatus.PASSED for st in sub_statuses):
            matched = True
        elif all(st == RuleEvaluationStatus.FAILED for st in sub_statuses):
            matched = False
        else:
            unresolved_status = _priority_unresolved(sub_statuses)

    clause_summary = "; ".join(sub_notes)
    if matched is None:
        assert unresolved_status is not None
        if unresolved_status == RuleEvaluationStatus.MISSING_DATA and missing_clause_fields:
            return (
                unresolved_status,
                None,
                f"Compound {combiner.upper()} missing field(s): {', '.join(missing_clause_fields)} ({clause_summary}).",
            )
        return (
            unresolved_status,
            None,
            f"Compound {combiner.upper()} requires resolution ({clause_summary}).",
        )

    if not rule.is_exclusion:
        if matched:
            return (
                RuleEvaluationStatus.PASSED,
                None,
                f"Compound {combiner.upper()} condition satisfied ({clause_summary}).",
            )
        return (
            RuleEvaluationStatus.FAILED,
            None,
            f"Compound {combiner.upper()} condition not met ({clause_summary}).",
        )

    if not matched:
        return (
            RuleEvaluationStatus.PASSED,
            None,
            f"Compound {combiner.upper()} exclusion not triggered ({clause_summary}).",
        )

    verified_exemption = _matches_exemption(rule.rule_value, _verified_exemption_candidates(applicant))
    if verified_exemption is not None:
        return (
            RuleEvaluationStatus.PASSED,
            None,
            f"Compound exclusion matched, and verified statutory exemption '{verified_exemption}' applies.",
        )

    declared_exemption = _matches_exemption(rule.rule_value, applicant.exemptions)
    if declared_exemption is not None:
        return (
            RuleEvaluationStatus.MANUAL_REVIEW,
            None,
            f"Compound exclusion matched; self-declared statutory exemption '{declared_exemption}' "
            "requires official document verification before overriding a verified exclusion.",
        )

    hint = _format_exemptions_hint(rule.rule_value)
    return (
        RuleEvaluationStatus.FAILED,
        None,
        f"Compound {combiner.upper()} exclusion triggered ({clause_summary}){hint}.",
    )


def evaluate_rule(
    rule: LoadedRule,
    applicant: ApplicantData,
    conflicted_fields: set[str],
) -> tuple[RuleEvaluationStatus, Any | None, str | None]:
    """Deterministically evaluate a single eligibility rule against validated applicant data."""
    raw_val = applicant.fields.get(rule.field_name)

    if not is_rule_verified(rule):
        return (
            RuleEvaluationStatus.UNVERIFIED_RULE,
            raw_val,
            f"Rule is marked {rule.review_status.value} and cannot be used for a definitive decision.",
        )

    try:
        op = RuleOperator(rule.operator)
    except ValueError:
        return (
            RuleEvaluationStatus.MANUAL_REVIEW,
            raw_val,
            f"Unsupported rule operator '{rule.operator}'.",
        )

    if op == RuleOperator.CUSTOM:
        if isinstance(rule.rule_value, dict) and (
            "all_of" in rule.rule_value or "any_of" in rule.rule_value
        ):
            return _evaluate_compound_rule(rule, applicant, conflicted_fields)
        return (
            RuleEvaluationStatus.MANUAL_REVIEW,
            raw_val,
            "Rule uses CUSTOM logic and requires manual policy verification.",
        )

    if rule.field_name in conflicted_fields:
        return (
            RuleEvaluationStatus.CONFLICTING_DATA,
            raw_val,
            f"Conflicting applicant values detected for '{rule.field_name}'.",
        )

    if _is_missing_value(raw_val):
        return (
            RuleEvaluationStatus.MISSING_DATA,
            None,
            f"Required information '{rule.field_name}' was not provided.",
        )

    matched: bool | None = None
    err_note: str | None = None

    if op in (RuleOperator.EQ, RuleOperator.NEQ):
        keys = _EXCLUSION_EQ_KEYS if rule.is_exclusion else _INCLUSION_EQ_KEYS
        key_err, target = _validate_rule_keys(rule.rule_value, keys)
        if key_err is not None:
            return (
                RuleEvaluationStatus.MANUAL_REVIEW,
                raw_val,
                f"Rule '{rule.rule_key}' configuration requires review: {key_err}.",
            )
        if target is None or not isinstance(target, (bool, int, float, str)):
            return (
                RuleEvaluationStatus.MANUAL_REVIEW,
                raw_val,
                f"Rule '{rule.rule_key}' has an invalid or null comparison target.",
            )
        eq_res, err_note = _evaluate_eq(raw_val, target)
        if eq_res is not None:
            matched = eq_res if op == RuleOperator.EQ else not eq_res

    elif op in (RuleOperator.LT, RuleOperator.LTE, RuleOperator.GT, RuleOperator.GTE):
        key_err, threshold = _validate_rule_keys(rule.rule_value, _NUMERIC_KEYS)
        if key_err is not None:
            return (
                RuleEvaluationStatus.MANUAL_REVIEW,
                raw_val,
                f"Rule '{rule.rule_key}' configuration requires review: {key_err}.",
            )
        if not is_number(threshold):
            return (
                RuleEvaluationStatus.MANUAL_REVIEW,
                raw_val,
                f"Rule '{rule.rule_key}' is missing a valid numeric threshold.",
            )
        matched, err_note = _evaluate_numeric_cmp(op, raw_val, threshold)

    elif op == RuleOperator.BETWEEN:
        state, between_res, msg = _evaluate_between(raw_val, rule.rule_value)
        if state == "MANUAL_REVIEW":
            return RuleEvaluationStatus.MANUAL_REVIEW, raw_val, msg
        if state == "INVALID_DATA":
            return RuleEvaluationStatus.INVALID_DATA, raw_val, msg
        matched = between_res

    elif op in (RuleOperator.IN, RuleOperator.NOT_IN):
        key_err, items = _validate_rule_keys(rule.rule_value, _COLLECTION_KEYS)
        if key_err is not None:
            return (
                RuleEvaluationStatus.MANUAL_REVIEW,
                raw_val,
                f"Rule '{rule.rule_key}' configuration requires review: {key_err}.",
            )
        if not isinstance(items, list) or not items:
            return (
                RuleEvaluationStatus.MANUAL_REVIEW,
                raw_val,
                f"Rule '{rule.rule_key}' is missing a list of allowed/excluded values.",
            )
        state, col_res, msg = _evaluate_collection(op, raw_val, items, rule.is_exclusion)
        if state == "MANUAL_REVIEW":
            return RuleEvaluationStatus.MANUAL_REVIEW, raw_val, msg
        if state == "MISSING_DATA":
            return RuleEvaluationStatus.MISSING_DATA, None, msg
        if state == "INVALID_DATA":
            return RuleEvaluationStatus.INVALID_DATA, raw_val, msg
        matched = col_res

    elif op == RuleOperator.EXISTS:
        key_err, _ = _validate_rule_keys(rule.rule_value, ("required",), require_single_target=False)
        if key_err is not None:
            return (
                RuleEvaluationStatus.MANUAL_REVIEW,
                raw_val,
                f"Rule '{rule.rule_key}' configuration requires review: {key_err}.",
            )
        if "required" in rule.rule_value and rule.rule_value["required"] is not True:
            return (
                RuleEvaluationStatus.MANUAL_REVIEW,
                raw_val,
                f"Rule '{rule.rule_key}' EXISTS rule has non-true 'required' flag.",
            )
        matched = True

    if matched is None:
        return RuleEvaluationStatus.INVALID_DATA, raw_val, err_note or "Invalid applicant field type."

    if not rule.is_exclusion:
        if matched:
            return RuleEvaluationStatus.PASSED, raw_val, "Inclusion condition satisfied."
        return RuleEvaluationStatus.FAILED, raw_val, "Inclusion condition not met."

    if not matched:
        return RuleEvaluationStatus.PASSED, raw_val, "Exclusion condition not triggered."

    verified_exemption = _matches_exemption(rule.rule_value, _verified_exemption_candidates(applicant))
    if verified_exemption is not None:
        return (
            RuleEvaluationStatus.PASSED,
            raw_val,
            f"Exclusion condition matched, and verified statutory exemption '{verified_exemption}' applies.",
        )

    declared_exemption = _matches_exemption(rule.rule_value, applicant.exemptions)
    if declared_exemption is not None:
        return (
            RuleEvaluationStatus.MANUAL_REVIEW,
            raw_val,
            f"Exclusion condition matched; self-declared statutory exemption '{declared_exemption}' "
            "requires official document verification before overriding a verified exclusion.",
        )

    hint = _format_exemptions_hint(rule.rule_value)
    return (
        RuleEvaluationStatus.FAILED,
        raw_val,
        f"Exclusion condition triggered; applicant falls under an excluded category{hint}.",
    )
