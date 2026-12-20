"""Idempotent, validated database seed runner for SchemeProof AI.

Usage:
    python -m app.db.seed
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_session_factory
from app.models import (
    EligibilityRule,
    RequiredDocument,
    Scheme,
    SchemeCategory,
    SchemeSource,
)
from app.schemas.seed import CategorySeed, SchemeSeed

logger = logging.getLogger(__name__)

SEED_DATA_DIR = Path(__file__).resolve().parent / "seed_data"
CATEGORIES_FILE = SEED_DATA_DIR / "categories.json"
SCHEME_FILES = (
    SEED_DATA_DIR / "pm_kisan.json",
    SEED_DATA_DIR / "ap_post_matric_scholarship.json",
    SEED_DATA_DIR / "central_schemes_catalog.json",
    SEED_DATA_DIR / "ap_state_schemes_catalog.json",
)


@dataclass(frozen=True)
class SeedSummary:
    categories: int
    schemes: int
    sources: int
    eligibility_rules: int
    required_documents: int


def load_seed_payloads(
    categories_file: Path = CATEGORIES_FILE,
    scheme_files: tuple[Path, ...] = SCHEME_FILES,
) -> tuple[list[CategorySeed], list[SchemeSeed]]:
    """Load and strictly validate all seed JSON files via Pydantic before touching the DB."""
    raw_categories = json.loads(categories_file.read_text(encoding="utf-8"))
    categories = [CategorySeed.model_validate(item) for item in raw_categories]
    category_slugs = {c.slug for c in categories}

    schemes: list[SchemeSeed] = []
    seen_slugs: set[str] = set()
    for path in scheme_files:
        raw_payload = json.loads(path.read_text(encoding="utf-8"))
        entries = raw_payload if isinstance(raw_payload, list) else [raw_payload]
        for raw_scheme in entries:
            scheme = SchemeSeed.model_validate(raw_scheme)
            if scheme.slug in seen_slugs:
                raise ValueError(f"Duplicate scheme slug '{scheme.slug}' detected in seed data")
            seen_slugs.add(scheme.slug)
            if scheme.category_slug not in category_slugs:
                raise ValueError(
                    f"Scheme '{scheme.slug}' references unknown category_slug '{scheme.category_slug}'"
                )
            schemes.append(scheme)

    return categories, schemes


def _upsert_category(session: Session, data: CategorySeed) -> SchemeCategory:
    existing = session.scalar(select(SchemeCategory).where(SchemeCategory.slug == data.slug))
    name_dict = data.name.model_dump()
    desc_dict = data.description.model_dump() if data.description else None
    if existing is None:
        existing = SchemeCategory(slug=data.slug, name=name_dict, description=desc_dict)
        session.add(existing)
    else:
        existing.name = name_dict
        existing.description = desc_dict
    session.flush()
    return existing


def _upsert_scheme(session: Session, data: SchemeSeed, category: SchemeCategory) -> Scheme:
    existing = session.scalar(select(Scheme).where(Scheme.slug == data.slug))
    fields = {
        "category_id": category.id,
        "government_level": data.government_level,
        "state_code": data.state_code,
        "department": data.department.model_dump(),
        "name": data.name.model_dump(),
        "short_description": data.short_description.model_dump(),
        "benefit_summary": data.benefit_summary.model_dump() if data.benefit_summary else None,
        "application_process": data.application_process.model_dump() if data.application_process else None,
        "application_url": data.application_url,
        "official_url": data.official_url,
        "verification_status": data.verification_status,
        "last_verified_at": data.last_verified_at,
        "is_active": data.is_active,
    }
    if existing is None:
        existing = Scheme(slug=data.slug, **fields)
        session.add(existing)
    else:
        for key, value in fields.items():
            setattr(existing, key, value)
    session.flush()
    return existing


def seed_database(
    session: Session,
    categories_file: Path = CATEGORIES_FILE,
    scheme_files: tuple[Path, ...] = SCHEME_FILES,
) -> SeedSummary:
    """Idempotently upsert all verified categories, schemes, sources, rules, and documents."""
    categories_data, schemes_data = load_seed_payloads(categories_file, scheme_files)

    category_map: dict[str, SchemeCategory] = {}
    for cat_data in categories_data:
        category_map[cat_data.slug] = _upsert_category(session, cat_data)

    total_sources = 0
    total_rules = 0
    total_docs = 0

    for scheme_data in schemes_data:
        scheme = _upsert_scheme(session, scheme_data, category_map[scheme_data.category_slug])

        source_map: dict[str, SchemeSource] = {}
        for src_data in scheme_data.sources:
            src = session.scalar(
                select(SchemeSource).where(
                    SchemeSource.scheme_id == scheme.id,
                    SchemeSource.source_key == src_data.source_key,
                )
            )
            src_fields = {
                "title": src_data.title,
                "url": src_data.url,
                "authority": src_data.authority,
                "document_type": src_data.document_type,
                "published_date": src_data.published_date,
                "accessed_at": src_data.accessed_at,
                "notes": src_data.notes,
            }
            if src is None:
                src = SchemeSource(scheme_id=scheme.id, source_key=src_data.source_key, **src_fields)
                session.add(src)
            else:
                for key, value in src_fields.items():
                    setattr(src, key, value)
            session.flush()
            source_map[src_data.source_key] = src
            total_sources += 1

        for rule_data in scheme_data.eligibility_rules:
            rule = session.scalar(
                select(EligibilityRule).where(
                    EligibilityRule.scheme_id == scheme.id,
                    EligibilityRule.rule_key == rule_data.rule_key,
                )
            )
            rule_fields = {
                "source_id": source_map[rule_data.source_key].id,
                "field_name": rule_data.field_name,
                "operator": rule_data.operator,
                "rule_value": rule_data.rule_value,
                "description": rule_data.description.model_dump(),
                "is_mandatory": rule_data.is_mandatory,
                "is_exclusion": rule_data.is_exclusion,
                "review_status": rule_data.review_status,
                "source_excerpt": rule_data.source_excerpt,
            }
            if rule is None:
                rule = EligibilityRule(scheme_id=scheme.id, rule_key=rule_data.rule_key, **rule_fields)
                session.add(rule)
            else:
                for key, value in rule_fields.items():
                    setattr(rule, key, value)
            total_rules += 1

        for doc_data in scheme_data.required_documents:
            doc = session.scalar(
                select(RequiredDocument).where(
                    RequiredDocument.scheme_id == scheme.id,
                    RequiredDocument.document_key == doc_data.document_key,
                )
            )
            doc_fields = {
                "source_id": source_map[doc_data.source_key].id,
                "name": doc_data.name.model_dump(),
                "description": doc_data.description.model_dump() if doc_data.description else None,
                "is_mandatory": doc_data.is_mandatory,
                "review_status": doc_data.review_status,
            }
            if doc is None:
                doc = RequiredDocument(
                    scheme_id=scheme.id,
                    document_key=doc_data.document_key,
                    **doc_fields,
                )
                session.add(doc)
            else:
                for key, value in doc_fields.items():
                    setattr(doc, key, value)
            total_docs += 1

    session.commit()
    return SeedSummary(
        categories=len(categories_data),
        schemes=len(schemes_data),
        sources=total_sources,
        eligibility_rules=total_rules,
        required_documents=total_docs,
    )


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    factory = get_session_factory()
    if factory is None:
        raise SystemExit("DATABASE_URL is not configured. Set it in backend/.env or environment.")
    with factory() as session:
        summary = seed_database(session)
    logger.info(
        "Seed complete: %d categories, %d schemes, %d sources, %d rules, %d documents.",
        summary.categories,
        summary.schemes,
        summary.sources,
        summary.eligibility_rules,
        summary.required_documents,
    )


if __name__ == "__main__":
    main()
