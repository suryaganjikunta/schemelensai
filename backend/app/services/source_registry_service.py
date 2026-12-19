"""Government official-source registry with freshness checks and deterministic change detection."""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from datetime import date
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models import EligibilityRule, GovernmentLevel, RequiredDocument, Scheme, VerificationStatus


def compute_source_freshness(accessed_at: date, *, today: date | None = None) -> tuple[int, str]:
    """Return (age_days, freshness_status) where FRESH <= 90d, AGING <= 180d, STALE > 180d."""
    ref_day = today or date.today()
    age_days = max(0, (ref_day - accessed_at).days)
    if age_days <= 90:
        return age_days, "FRESH"
    if age_days <= 180:
        return age_days, "AGING"
    return age_days, "STALE"


def compute_scheme_fingerprint(scheme: Scheme) -> str:
    """Compute a deterministic 16-hex SHA-256 change fingerprint over canonical scheme content."""
    canonical = {
        "slug": scheme.slug,
        "verification_status": str(scheme.verification_status),
        "official_url": scheme.official_url,
        "benefit_summary": scheme.benefit_summary,
        "rules": sorted(
            [
                {
                    "key": r.rule_key,
                    "field": r.field_name,
                    "op": str(r.operator),
                    "value": r.rule_value,
                    "mandatory": r.is_mandatory,
                    "exclusion": r.is_exclusion,
                    "review_status": str(r.review_status),
                }
                for r in scheme.eligibility_rules
            ],
            key=lambda x: x["key"],
        ),
        "documents": sorted(
            [
                {
                    "key": d.document_key,
                    "mandatory": d.is_mandatory,
                    "review_status": str(d.review_status),
                }
                for d in scheme.required_documents
            ],
            key=lambda x: x["key"],
        ),
        "sources": sorted(
            [
                {
                    "key": s.source_key,
                    "url": s.url,
                    "accessed_at": s.accessed_at.isoformat(),
                }
                for s in scheme.sources
            ],
            key=lambda x: x["key"],
        ),
    }
    encoded = json.dumps(canonical, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()[:16]


def get_source_registry(
    session: Session,
    *,
    government_level: GovernmentLevel | None = None,
    verification_status: VerificationStatus | None = None,
    today: date | None = None,
) -> dict[str, Any]:
    """Return official source registry records, freshness diagnostics, and SHA-256 fingerprints."""
    stmt = (
        select(Scheme)
        .where(Scheme.is_active.is_(True))
        .order_by(Scheme.slug.asc())
        .options(
            selectinload(Scheme.sources),
            selectinload(Scheme.eligibility_rules).selectinload(EligibilityRule.source),
            selectinload(Scheme.required_documents).selectinload(RequiredDocument.source),
        )
    )
    if government_level is not None:
        stmt = stmt.where(Scheme.government_level == government_level)
    if verification_status is not None:
        stmt = stmt.where(Scheme.verification_status == verification_status)

    schemes = list(session.scalars(stmt).all())
    by_verification: Counter[str] = Counter()
    freshness_counts: Counter[str] = Counter({"FRESH": 0, "AGING": 0, "STALE": 0})
    central_count = 0
    state_count = 0
    total_sources = 0

    scheme_entries: list[dict[str, Any]] = []
    for scheme in schemes:
        ver_status = str(scheme.verification_status.value if hasattr(scheme.verification_status, "value") else scheme.verification_status)
        gov_level = str(scheme.government_level.value if hasattr(scheme.government_level, "value") else scheme.government_level)
        by_verification[ver_status] += 1
        if gov_level == "CENTRAL":
            central_count += 1
        else:
            state_count += 1

        src_items: list[dict[str, Any]] = []
        for src in sorted(scheme.sources, key=lambda s: s.source_key):
            age_days, freshness = compute_source_freshness(src.accessed_at, today=today)
            freshness_counts[freshness] += 1
            total_sources += 1
            src_items.append(
                {
                    "source_key": src.source_key,
                    "title": src.title,
                    "url": src.url,
                    "authority": src.authority,
                    "document_type": src.document_type,
                    "published_date": src.published_date.isoformat() if src.published_date else None,
                    "accessed_at": src.accessed_at.isoformat(),
                    "age_days": age_days,
                    "freshness_status": freshness,
                    "notes": src.notes,
                }
            )

        verified_rules = sum(
            1
            for r in scheme.eligibility_rules
            if str(r.review_status.value if hasattr(r.review_status, "value") else r.review_status) == "VERIFIED"
        )
        needs_review_rules = len(scheme.eligibility_rules) - verified_rules

        scheme_entries.append(
            {
                "slug": scheme.slug,
                "name": scheme.name,
                "government_level": gov_level,
                "state_code": scheme.state_code,
                "verification_status": ver_status,
                "official_url": scheme.official_url,
                "last_verified_at": scheme.last_verified_at.isoformat() if scheme.last_verified_at else None,
                "verified_rules_count": verified_rules,
                "needs_review_rules_count": needs_review_rules,
                "change_fingerprint": compute_scheme_fingerprint(scheme),
                "sources": src_items,
            }
        )

    return {
        "summary": {
            "total_schemes": len(schemes),
            "total_sources": total_sources,
            "central_schemes": central_count,
            "state_schemes": state_count,
            "by_verification_status": dict(sorted(by_verification.items())),
            "freshness_counts": dict(sorted(freshness_counts.items())),
        },
        "schemes": scheme_entries,
    }
