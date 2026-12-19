"""Read-only SQLAlchemy context builder for grounded scheme explanations and Q&A."""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import urlparse

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.ai.types import (
    GroundedDocument,
    GroundedRule,
    GroundedSchemeContext,
    GroundedSource,
    GroundingBundle,
    Language,
)
from app.models import EligibilityRule, RequiredDocument, ReviewStatus, Scheme

_TOKEN_RE = re.compile(r"[^\w\u0900-\u097f\u0c00-\u0c7f]+", re.UNICODE)

# Generic policy/query words and non-unique title words excluded from token matching
# so unrelated scheme queries (e.g. "income limits for Ayushman Bharat") do not false-match.
_GENERIC_STOPWORDS = frozenset(
    {
        "a",
        "abhiyan",
        "about",
        "account",
        "age",
        "all",
        "am",
        "amount",
        "an",
        "and",
        "andhra",
        "annual",
        "any",
        "ap",
        "apply",
        "are",
        "available",
        "bank",
        "benefit",
        "benefits",
        "bharat",
        "can",
        "caste",
        "category",
        "central",
        "check",
        "chief",
        "criteria",
        "deadline",
        "deadlines",
        "department",
        "details",
        "direct",
        "do",
        "document",
        "documents",
        "does",
        "eligibility",
        "eligible",
        "explain",
        "families",
        "family",
        "fee",
        "fees",
        "for",
        "from",
        "get",
        "give",
        "government",
        "have",
        "help",
        "how",
        "i",
        "in",
        "income",
        "india",
        "indian",
        "info",
        "information",
        "is",
        "land",
        "limit",
        "limits",
        "list",
        "me",
        "minister",
        "ministry",
        "assistance",
        "banking",
        "bharosa",
        "camp",
        "card",
        "child",
        "civic",
        "coverage",
        "distribution",
        "employment",
        "energy",
        "free",
        "health",
        "inclusion",
        "infrastructure",
        "insurance",
        "local",
        "mission",
        "money",
        "monthly",
        "nutrition",
        "office",
        "public",
        "registration",
        "sanitation",
        "saving",
        "savings",
        "security",
        "social",
        "system",
        "ward",
        "women",
        "mukhyamantri",
        "my",
        "national",
        "need",
        "needed",
        "of",
        "official",
        "on",
        "or",
        "overview",
        "pension",
        "please",
        "pm",
        "portal",
        "post",
        "pradesh",
        "pradhan",
        "program",
        "programme",
        "provide",
        "qualify",
        "question",
        "registered",
        "require",
        "required",
        "requirements",
        "rule",
        "rules",
        "schedule",
        "scheme",
        "schemes",
        "sector",
        "show",
        "source",
        "sources",
        "state",
        "status",
        "summary",
        "support",
        "tax",
        "telangana",
        "tell",
        "the",
        "their",
        "these",
        "this",
        "to",
        "today",
        "transfer",
        "verified",
        "weather",
        "welfare",
        "what",
        "when",
        "where",
        "which",
        "who",
        "why",
        "will",
        "with",
        "year",
        "years",
        "yojana",
        "mantri",
        "ప్రధాన",
        "మంత్రి",
        "ఆంధ్రప్రదేశ్",
        "పథకం",
        "పథకాలు",
        "పథకాల",
        "ప్రభుత్వ",
        "వివరాలు",
        "అర్హత",
        "నియమాలు",
        "నిబంధనలు",
        "పత్రాలు",
        "డాక్యుమెంట్లు",
        "ప్రయోజనాలు",
        "లాభాలు",
        "గురించి",
        "చెప్పండి",
        "ఏమిటి",
        "ఏ",
        "నాకు",
        "నేను",
    }
)

_REGISTRY_QUERY_PHRASES = (
    "what schemes",
    "which schemes",
    "list schemes",
    "available schemes",
    "registered schemes",
    "all schemes",
    "show schemes",
    "supported schemes",
    "ఏ పథకాలు",
    "నమోదైన పథకాలు",
    "పథకాల జాబితా",
    "అందుబాటులో ఉన్న పథకాలు",
)


def pick_localized_field(
    en: str | None,
    te: str | None,
    language: Language,
) -> tuple[str, bool]:
    """Select localized text with English fallback, reporting whether fallback occurred."""
    if language == "te":
        if isinstance(te, str) and te.strip():
            return te.strip(), False
        fallback = en.strip() if isinstance(en, str) else ""
        return fallback, bool(fallback)
    return (en.strip() if isinstance(en, str) else ""), False


def _to_grounded_source(src: Any) -> GroundedSource:
    return GroundedSource(
        source_key=src.source_key,
        title=src.title,
        url=src.url,
        authority=src.authority,
        document_type=src.document_type,
        published_date=src.published_date,
        accessed_at=src.accessed_at,
        notes=src.notes,
    )


def build_scheme_context_from_orm(scheme: Scheme) -> GroundedSchemeContext:
    """Convert an eager-loaded SQLAlchemy Scheme ORM object into a GroundedSchemeContext."""
    sorted_sources = tuple(
        _to_grounded_source(src) for src in sorted(scheme.sources, key=lambda s: s.source_key)
    )
    sorted_rules = sorted(scheme.eligibility_rules, key=lambda r: r.rule_key)
    sorted_docs = sorted(scheme.required_documents, key=lambda d: d.document_key)

    verified_rules: list[GroundedRule] = []
    unverified_rules: list[GroundedRule] = []
    for rule in sorted_rules:
        item = GroundedRule(
            rule_key=rule.rule_key,
            field_name=rule.field_name,
            operator=rule.operator.value if hasattr(rule.operator, "value") else str(rule.operator),
            description_en=str(rule.description.get("en", "")),
            description_te=rule.description.get("te"),
            is_mandatory=bool(rule.is_mandatory),
            is_exclusion=bool(rule.is_exclusion),
            review_status=(
                rule.review_status.value
                if hasattr(rule.review_status, "value")
                else str(rule.review_status)
            ),
            source_key=rule.source.source_key,
            source_excerpt=rule.source_excerpt,
        )
        if rule.review_status == ReviewStatus.VERIFIED:
            verified_rules.append(item)
        else:
            unverified_rules.append(item)

    verified_docs: list[GroundedDocument] = []
    unverified_docs: list[GroundedDocument] = []
    for doc in sorted_docs:
        item_doc = GroundedDocument(
            document_key=doc.document_key,
            name_en=str(doc.name.get("en", "")),
            name_te=doc.name.get("te"),
            description_en=str(doc.description.get("en", "")) if doc.description else None,
            description_te=doc.description.get("te") if doc.description else None,
            is_mandatory=bool(doc.is_mandatory),
            review_status=(
                doc.review_status.value
                if hasattr(doc.review_status, "value")
                else str(doc.review_status)
            ),
            source_key=doc.source.source_key,
        )
        if doc.review_status == ReviewStatus.VERIFIED:
            verified_docs.append(item_doc)
        else:
            unverified_docs.append(item_doc)

    return GroundedSchemeContext(
        slug=scheme.slug,
        category_slug=scheme.category.slug,
        category_name_en=str(scheme.category.name.get("en", "")),
        category_name_te=scheme.category.name.get("te"),
        name_en=str(scheme.name.get("en", "")),
        name_te=scheme.name.get("te"),
        short_description_en=str(scheme.short_description.get("en", "")),
        short_description_te=scheme.short_description.get("te"),
        benefit_summary_en=(
            str(scheme.benefit_summary.get("en", "")) if scheme.benefit_summary else None
        ),
        benefit_summary_te=scheme.benefit_summary.get("te") if scheme.benefit_summary else None,
        department_en=str(scheme.department.get("en", "")),
        department_te=scheme.department.get("te"),
        government_level=(
            scheme.government_level.value
            if hasattr(scheme.government_level, "value")
            else str(scheme.government_level)
        ),
        state_code=scheme.state_code,
        official_url=scheme.official_url,
        verification_status=(
            scheme.verification_status.value
            if hasattr(scheme.verification_status, "value")
            else str(scheme.verification_status)
        ),
        last_verified_at=scheme.last_verified_at,
        is_active=bool(scheme.is_active),
        verified_rules=tuple(verified_rules),
        unverified_rules=tuple(unverified_rules),
        verified_documents=tuple(verified_docs),
        unverified_documents=tuple(unverified_docs),
        sources=sorted_sources,
    )


def _build_bundle(contexts: list[GroundedSchemeContext]) -> GroundingBundle:
    ordered_contexts = sorted(contexts, key=lambda c: c.slug)
    seen_sources: dict[str, GroundedSource] = {}
    warnings: list[str] = []

    for ctx in ordered_contexts:
        for src in ctx.sources:
            seen_sources.setdefault(src.source_key, src)

        if (
            ctx.verification_status != "VERIFIED"
            or ctx.unverified_rules
            or ctx.unverified_documents
        ):
            warnings.append(
                f"{ctx.name_en} ({ctx.verification_status}): "
                f"{len(ctx.unverified_rules)} rule(s) and {len(ctx.unverified_documents)} "
                f"document(s) are marked NEEDS_REVIEW/unverified pending official Government Order confirmation."
            )

    sources = tuple(sorted(seen_sources.values(), key=lambda s: s.source_key))
    allowlisted = frozenset(src.source_key for src in sources)
    return GroundingBundle(
        schemes=tuple(ordered_contexts),
        sources=sources,
        allowlisted_source_keys=allowlisted,
        has_unverified_content=bool(warnings),
        unverified_warnings=tuple(warnings),
    )


def _load_scheme_stmt(slug: str | None = None):
    stmt = select(Scheme).options(
        selectinload(Scheme.category),
        selectinload(Scheme.sources),
        selectinload(Scheme.eligibility_rules).selectinload(EligibilityRule.source),
        selectinload(Scheme.required_documents).selectinload(RequiredDocument.source),
    )
    if slug is not None:
        return stmt.where(Scheme.slug == slug)
    return stmt.where(Scheme.is_active.is_(True)).order_by(Scheme.slug.asc())


def build_grounding_for_scheme(session: Session, slug: str) -> GroundingBundle | None:
    """Load database grounding for one scheme by slug, or return None if unknown."""
    scheme = session.scalar(_load_scheme_stmt(slug))
    if scheme is None:
        return None
    return _build_bundle([build_scheme_context_from_orm(scheme)])


def _normalize_token(token: str) -> str:
    if token.isascii() and len(token) >= 5 and token.endswith("s") and not token.endswith("ss"):
        return token[:-1]
    return token


def _tokenize(text: str) -> set[str]:
    tokens = {_normalize_token(tok) for tok in _TOKEN_RE.split(text.lower()) if tok}
    return {
        tok
        for tok in tokens
        if len(tok) >= 3 and tok not in _GENERIC_STOPWORDS
    }


def _score_scheme_match(ctx: GroundedSchemeContext, question_lower: str, query_tokens: set[str]) -> int:
    score = 0
    if ctx.slug.lower() in question_lower:
        score += 10

    phrase_candidates = [
        ctx.name_en.lower(),
        ctx.slug.replace("-", " "),
        ctx.category_slug.replace("-", " "),
    ]
    if ctx.name_te:
        phrase_candidates.append(ctx.name_te.lower())

    host_label = ""
    if ctx.official_url:
        host = (urlparse(ctx.official_url).hostname or "").lower()
        if host and host in question_lower:
            score += 8
        host_label = host.split(".")[0] if host else ""

    for phrase in phrase_candidates:
        if len(phrase) >= 4 and phrase in question_lower:
            score += 6

    # Match strictly on scheme identity and category fields (never prose descriptions)
    # so generic policy terms like "income" or "bank" never select an unrelated scheme.
    identity_text = " ".join(
        part
        for part in (
            ctx.slug.replace("-", " "),
            ctx.name_en,
            ctx.name_te or "",
            host_label,
            ctx.category_slug.replace("-", " "),
            ctx.category_name_en,
            ctx.category_name_te or "",
        )
        if part
    )
    identity_tokens = _tokenize(identity_text)
    overlap = query_tokens & identity_tokens
    score += len(overlap) * 3

    # Handle Telugu suffix inflection on non-ASCII identity tokens (e.g. "స్కాలర్‌షిప్" vs "స్కాలర్‌షిప్‌లు").
    non_ascii_query = {t for t in query_tokens if not t.isascii() and len(t) >= 4 and t not in overlap}
    non_ascii_identity = {t for t in identity_tokens if not t.isascii() and len(t) >= 4}
    for qt in non_ascii_query:
        if any(qt.startswith(it) or it.startswith(qt) for it in non_ascii_identity):
            score += 3

    return score


def build_grounding_for_question(
    session: Session,
    question: str,
    *,
    scheme_slug: str | None = None,
) -> GroundingBundle:
    """Load closed-world scheme grounding matching a user question or explicit slug."""
    if scheme_slug is not None and scheme_slug.strip():
        bundle = build_grounding_for_scheme(session, scheme_slug.strip())
        if bundle is None:
            raise LookupError(f"Scheme '{scheme_slug.strip()}' not found")
        return bundle

    schemes = list(session.scalars(_load_scheme_stmt(None)).all())
    contexts = [build_scheme_context_from_orm(s) for s in schemes]
    if not contexts:
        return _build_bundle([])

    question_lower = question.lower().strip()
    if any(phrase in question_lower for phrase in _REGISTRY_QUERY_PHRASES):
        return _build_bundle(contexts)

    query_tokens = _tokenize(question_lower)
    if not query_tokens:
        return _build_bundle([])

    scored = [
        (score, ctx)
        for ctx in contexts
        if (score := _score_scheme_match(ctx, question_lower, query_tokens)) > 0
    ]
    if not scored:
        return _build_bundle([])

    scored.sort(key=lambda pair: (-pair[0], pair[1].slug))
    top_score = scored[0][0]
    matched = [ctx for score, ctx in scored if score >= max(2, top_score // 2)]
    return _build_bundle(matched)


def serialize_grounding_for_prompt(bundle: GroundingBundle, language: Language) -> dict[str, Any]:
    """Serialize GroundingBundle into strict verified/unverified prompt JSON."""
    schemes_payload: list[dict[str, Any]] = []
    for ctx in bundle.schemes:
        name, _ = pick_localized_field(ctx.name_en, ctx.name_te, language)
        short_desc, _ = pick_localized_field(
            ctx.short_description_en, ctx.short_description_te, language
        )
        benefit, _ = pick_localized_field(
            ctx.benefit_summary_en, ctx.benefit_summary_te, language
        )
        department, _ = pick_localized_field(ctx.department_en, ctx.department_te, language)

        schemes_payload.append(
            {
                "slug": ctx.slug,
                "name": name,
                "government_level": ctx.government_level,
                "state_code": ctx.state_code,
                "department": department,
                "verification_status": ctx.verification_status,
                "last_verified_at": ctx.last_verified_at.isoformat() if ctx.last_verified_at else None,
                "official_url": ctx.official_url,
                "short_description": short_desc,
                "benefit_summary": benefit or None,
                "verified_rules": [
                    {
                        "rule_key": r.rule_key,
                        "description": pick_localized_field(r.description_en, r.description_te, language)[0],
                        "is_mandatory": r.is_mandatory,
                        "is_exclusion": r.is_exclusion,
                        "review_status": r.review_status,
                        "source_key": r.source_key,
                        "source_excerpt": r.source_excerpt,
                    }
                    for r in ctx.verified_rules
                ],
                "needs_review_unverified_rules": [
                    {
                        "rule_key": r.rule_key,
                        "description": pick_localized_field(r.description_en, r.description_te, language)[0],
                        "is_mandatory": r.is_mandatory,
                        "is_exclusion": r.is_exclusion,
                        "review_status": r.review_status,
                        "source_key": r.source_key,
                        "source_excerpt": r.source_excerpt,
                    }
                    for r in ctx.unverified_rules
                ],
                "verified_documents": [
                    {
                        "document_key": d.document_key,
                        "name": pick_localized_field(d.name_en, d.name_te, language)[0],
                        "description": pick_localized_field(
                            d.description_en, d.description_te, language
                        )[0]
                        or None,
                        "is_mandatory": d.is_mandatory,
                        "review_status": d.review_status,
                        "source_key": d.source_key,
                    }
                    for d in ctx.verified_documents
                ],
                "needs_review_unverified_documents": [
                    {
                        "document_key": d.document_key,
                        "name": pick_localized_field(d.name_en, d.name_te, language)[0],
                        "description": pick_localized_field(
                            d.description_en, d.description_te, language
                        )[0]
                        or None,
                        "is_mandatory": d.is_mandatory,
                        "review_status": d.review_status,
                        "source_key": d.source_key,
                    }
                    for d in ctx.unverified_documents
                ],
            }
        )

    return {
        "schemes": schemes_payload,
        "official_sources": [
            {
                "source_key": s.source_key,
                "title": s.title,
                "url": s.url,
                "authority": s.authority,
                "document_type": s.document_type,
                "accessed_at": s.accessed_at.isoformat(),
            }
            for s in bundle.sources
        ],
    }
