from urllib.parse import urlparse

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload
from sqlalchemy.orm.exc import DetachedInstanceError

from app.eligibility.exceptions import InvalidSchemeConfigError
from app.eligibility.schemas import LoadedRule, LoadedScheme, SourceReference
from app.models import EligibilityRule, GovernmentLevel, ReviewStatus, Scheme, SchemeSource
from app.schemas.seed import SchemeSeed


def is_valid_http_url(url: str) -> bool:
    """Validate an HTTP(S) URL with a non-empty hostname and no embedded whitespace."""
    cleaned = url.strip()
    if not cleaned or any(ch.isspace() for ch in cleaned):
        return False
    parsed = urlparse(cleaned)
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc) and bool(parsed.hostname)


def validate_scheme_config(scheme: LoadedScheme) -> None:
    """Validate structural, URL, and source-integrity invariants for a LoadedScheme."""
    reasons: list[str] = []

    if not scheme.slug or not scheme.slug.strip():
        reasons.append("Scheme slug must not be empty")

    if not isinstance(scheme.name, dict) or not str(scheme.name.get("en", "")).strip():
        reasons.append("Scheme name must contain a non-empty 'en' string")

    if scheme.government_level == GovernmentLevel.CENTRAL and scheme.state_code is not None:
        reasons.append("Central schemes must not set state_code")

    if scheme.government_level == GovernmentLevel.STATE and (
        not scheme.state_code or not scheme.state_code.strip()
    ):
        reasons.append("State schemes must set a non-empty state_code")

    if scheme.official_url is not None and not is_valid_http_url(scheme.official_url):
        reasons.append(f"Scheme official_url is invalid: '{scheme.official_url}'")

    source_keys = [src.source_key for src in scheme.sources]
    if len(source_keys) != len(set(source_keys)):
        reasons.append("Duplicate source_key in scheme sources")

    for src in scheme.sources:
        if not is_valid_http_url(src.url):
            reasons.append(f"Source '{src.source_key}' has an invalid URL '{src.url}'")

    rule_keys = [rule.rule_key for rule in scheme.eligibility_rules]
    if len(rule_keys) != len(set(rule_keys)):
        reasons.append("Duplicate rule_key in scheme eligibility_rules")

    declared_source_keys = set(source_keys)
    for rule in scheme.eligibility_rules:
        if not is_valid_http_url(rule.source.url):
            reasons.append(f"Rule '{rule.rule_key}' has an invalid source URL '{rule.source.url}'")
        if declared_source_keys and rule.source.source_key not in declared_source_keys:
            reasons.append(
                f"Rule '{rule.rule_key}' cites source_key '{rule.source.source_key}' not in scheme sources"
            )

    if reasons:
        raise InvalidSchemeConfigError(scheme.slug, reasons)


def _source_from_orm(source: SchemeSource) -> SourceReference:
    return SourceReference(
        source_key=source.source_key,
        title=source.title,
        url=source.url,
        authority=source.authority,
        document_type=source.document_type,
        published_date=source.published_date,
        accessed_at=source.accessed_at,
        notes=source.notes,
    )


def load_scheme_from_orm(scheme: Scheme) -> LoadedScheme:
    """Convert an ORM Scheme (with eagerly loaded sources & rules) into a validated LoadedScheme."""
    try:
        sources = sorted(
            (_source_from_orm(src) for src in scheme.sources),
            key=lambda s: s.source_key,
        )
        loaded_rules: list[LoadedRule] = []
        for rule in sorted(scheme.eligibility_rules, key=lambda r: r.rule_key):
            if rule.source is None:
                raise InvalidSchemeConfigError(
                    scheme.slug,
                    [f"Rule '{rule.rule_key}' is missing a supporting source record"],
                )
            if (
                scheme.id is not None
                and rule.source.scheme_id is not None
                and rule.source.scheme_id != scheme.id
            ):
                raise InvalidSchemeConfigError(
                    scheme.slug,
                    [f"Rule '{rule.rule_key}' cites a source belonging to a different scheme"],
                )
            op_value = rule.operator.value if hasattr(rule.operator, "value") else str(rule.operator)
            loaded_rules.append(
                LoadedRule(
                    rule_key=rule.rule_key,
                    field_name=rule.field_name,
                    operator=op_value,
                    rule_value=rule.rule_value,
                    description=rule.description,
                    is_mandatory=rule.is_mandatory,
                    is_exclusion=rule.is_exclusion,
                    review_status=rule.review_status,
                    source_excerpt=rule.source_excerpt,
                    source=_source_from_orm(rule.source),
                )
            )
    except DetachedInstanceError as exc:
        raise InvalidSchemeConfigError(
            getattr(scheme, "slug", None),
            ["Scheme relationships must be eagerly loaded before evaluation"],
        ) from exc

    loaded = LoadedScheme(
        slug=scheme.slug,
        name=scheme.name,
        government_level=scheme.government_level,
        state_code=scheme.state_code,
        verification_status=scheme.verification_status,
        last_verified_at=scheme.last_verified_at,
        is_active=scheme.is_active,
        official_url=scheme.official_url,
        sources=sources,
        eligibility_rules=loaded_rules,
    )
    validate_scheme_config(loaded)
    return loaded


def load_scheme_from_seed(seed: SchemeSeed) -> LoadedScheme:
    """Convert a validated SchemeSeed schema into a validated LoadedScheme."""
    sources = sorted(
        (
            SourceReference(
                source_key=src.source_key,
                title=src.title,
                url=src.url,
                authority=src.authority,
                document_type=src.document_type,
                published_date=src.published_date,
                accessed_at=src.accessed_at,
                notes=src.notes,
            )
            for src in seed.sources
        ),
        key=lambda s: s.source_key,
    )
    source_map = {src.source_key: src for src in sources}

    loaded_rules = sorted(
        (
            LoadedRule(
                rule_key=rule.rule_key,
                field_name=rule.field_name,
                operator=rule.operator.value,
                rule_value=rule.rule_value,
                description=rule.description.model_dump(),
                is_mandatory=rule.is_mandatory,
                is_exclusion=rule.is_exclusion,
                review_status=rule.review_status,
                source_excerpt=rule.source_excerpt,
                source=source_map[rule.source_key],
            )
            for rule in seed.eligibility_rules
        ),
        key=lambda r: r.rule_key,
    )

    loaded = LoadedScheme(
        slug=seed.slug,
        name=seed.name.model_dump(),
        government_level=seed.government_level,
        state_code=seed.state_code,
        verification_status=seed.verification_status,
        last_verified_at=seed.last_verified_at,
        is_active=seed.is_active,
        official_url=seed.official_url,
        sources=sources,
        eligibility_rules=loaded_rules,
    )
    validate_scheme_config(loaded)
    return loaded


def load_scheme_by_slug(session: Session, slug: str) -> LoadedScheme:
    """Query a Scheme by slug with eager-loaded sources and rules."""
    stmt = (
        select(Scheme)
        .where(Scheme.slug == slug)
        .options(
            selectinload(Scheme.sources),
            selectinload(Scheme.eligibility_rules).selectinload(EligibilityRule.source),
        )
    )
    scheme = session.scalar(stmt)
    if scheme is None:
        raise LookupError(f"Scheme '{slug}' not found")
    return load_scheme_from_orm(scheme)


def _rule_field_names(rule: LoadedRule) -> list[str]:
    if rule.operator == "CUSTOM" and isinstance(rule.rule_value, dict) and (
        "all_of" in rule.rule_value or "any_of" in rule.rule_value
    ):
        from app.eligibility.evaluator import _extract_clause_fields

        nested = _extract_clause_fields(rule.rule_value)
        if nested:
            return nested
    return [rule.field_name]


def get_required_fields(scheme: LoadedScheme, verified_only: bool = True) -> list[str]:
    """Return ordered, deduplicated field names required by mandatory rules."""
    seen: set[str] = set()
    ordered: list[str] = []
    for rule in scheme.eligibility_rules:
        if not rule.is_mandatory:
            continue
        if verified_only and rule.review_status != ReviewStatus.VERIFIED:
            continue
        for fname in _rule_field_names(rule):
            if fname not in seen:
                seen.add(fname)
                ordered.append(fname)
    return ordered
