"""Internal typed data structures for the DB-grounded M6 AI Assistant."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Literal

Language = Literal["en", "te", "hi"]
AssistantMode = Literal["AI_GENERATED", "GROUNDED_FALLBACK", "ELIGIBILITY_REDIRECT"]
ExplanationFocus = Literal["overview", "benefits", "documents", "rules"]
QuestionIntent = Literal[
    "eligibility",
    "benefits",
    "documents",
    "rules",
    "sources",
    "overview",
    "general",
]


@dataclass(frozen=True)
class GroundedSource:
    """Official government or verified reference linked to a scheme."""

    source_key: str
    title: str
    url: str
    authority: str
    document_type: str
    published_date: date | None
    accessed_at: date
    notes: str | None


@dataclass(frozen=True)
class GroundedRule:
    """Normalized scheme eligibility rule with explicit verification status."""

    rule_key: str
    field_name: str
    operator: str
    description_en: str
    description_te: str | None
    is_mandatory: bool
    is_exclusion: bool
    review_status: str
    source_key: str
    source_excerpt: str | None


@dataclass(frozen=True)
class GroundedDocument:
    """Normalized required document record with explicit verification status."""

    document_key: str
    name_en: str
    name_te: str | None
    description_en: str | None
    description_te: str | None
    is_mandatory: bool
    review_status: str
    source_key: str


@dataclass(frozen=True)
class GroundedSchemeContext:
    """Complete read-only database context for a single scheme."""

    slug: str
    category_slug: str
    category_name_en: str
    category_name_te: str | None
    name_en: str
    name_te: str | None
    short_description_en: str
    short_description_te: str | None
    benefit_summary_en: str | None
    benefit_summary_te: str | None
    department_en: str
    department_te: str | None
    government_level: str
    state_code: str | None
    official_url: str | None
    verification_status: str
    last_verified_at: datetime | None
    is_active: bool
    verified_rules: tuple[GroundedRule, ...]
    unverified_rules: tuple[GroundedRule, ...]
    verified_documents: tuple[GroundedDocument, ...]
    unverified_documents: tuple[GroundedDocument, ...]
    sources: tuple[GroundedSource, ...]


@dataclass(frozen=True)
class GroundingBundle:
    """Closed-world database grounding payload passed to providers and validators."""

    schemes: tuple[GroundedSchemeContext, ...]
    sources: tuple[GroundedSource, ...]
    allowlisted_source_keys: frozenset[str]
    has_unverified_content: bool
    unverified_warnings: tuple[str, ...]


@dataclass(frozen=True)
class IntentDetectionResult:
    """Deterministic classification of citizen question intent."""

    intent: QuestionIntent
    is_personal_eligibility: bool
    matched_signals: tuple[str, ...]


@dataclass(frozen=True)
class AssistantAnswerDraft:
    """Unvalidated draft produced by a provider before post-generation verification."""

    answer: str
    cited_source_keys: tuple[str, ...]
    verified_facts_used: tuple[str, ...]
    provider_name: str
    fallback_reason: str | None = None


@dataclass(frozen=True)
class SchemeExplanationDraft:
    """Unvalidated plain-language explanation draft produced by a provider."""

    simple_summary: str
    key_benefits: tuple[str, ...]
    verified_requirements: tuple[str, ...]
    unverified_items: tuple[str, ...]
    cited_source_keys: tuple[str, ...]
    provider_name: str
    fallback_reason: str | None = None


@dataclass(frozen=True)
class ValidatedAssistantOutput:
    """Verified, source-grounded response safe to serialize to API consumers."""

    answer: str
    mode: AssistantMode
    language: Language
    matched_scheme_slugs: tuple[str, ...]
    redirect_to_eligibility_checker: bool
    eligibility_checker_paths: tuple[str, ...]
    verified_facts_used: tuple[str, ...]
    unverified_warnings: tuple[str, ...]
    sources: tuple[GroundedSource, ...]
    disclaimer: str
    fallback_notice: str | None
    provider_name: str


@dataclass(frozen=True)
class ValidatedSchemeExplanation:
    """Verified plain-language scheme explanation separated into verified vs unverified facts."""

    scheme_slug: str
    scheme_name: str
    verification_status: str
    language: Language
    mode: AssistantMode
    simple_summary: str
    key_benefits: tuple[str, ...]
    verified_requirements: tuple[str, ...]
    unverified_items: tuple[str, ...]
    required_documents: tuple[GroundedDocument, ...]
    sources: tuple[GroundedSource, ...]
    eligibility_checker_path: str
    disclaimer: str
    fallback_notice: str | None
    provider_name: str
