"""Typed internal structures for forwarded message verification (reusable by API, OCR, bots)."""

from __future__ import annotations

from dataclasses import dataclass

from app.ai.types import GroundedSource, Language
from app.verification.enums import (
    ClaimCheckStatus,
    IndicatorSeverity,
    MessageChannel,
    UrlTrustStatus,
    VerificationVerdict,
)


@dataclass(frozen=True)
class UrlFinding:
    url: str
    host: str
    status: UrlTrustStatus
    matched_scheme_slug: str | None
    official_url: str | None
    reason: str
    is_suspicious: bool


@dataclass(frozen=True)
class SuspiciousPhraseFinding:
    code: str
    category: str
    severity: IndicatorSeverity
    matched_phrase: str
    snippet: str
    reason: str


@dataclass(frozen=True)
class ClaimComparisonFinding:
    claim_type: str
    claimed_text: str
    status: ClaimCheckStatus
    expected_summary: str | None
    source_key: str | None
    reason: str


@dataclass(frozen=True)
class VerificationIndicator:
    code: str
    severity: IndicatorSeverity
    title: str
    detail: str


@dataclass(frozen=True)
class MatchedSchemeSummary:
    slug: str
    name_en: str
    name_te: str | None
    verification_status: str
    official_url: str | None


@dataclass(frozen=True)
class ClassifierAssessment:
    predicted_label: str
    confidence: float
    probabilities: dict[str, float]
    top_risk_terms: tuple[str, ...]
    train_sample_count: int


@dataclass(frozen=True)
class MessageVerificationResult:
    verdict: VerificationVerdict
    basis_note: str
    summary: str
    channel: MessageChannel
    language: Language
    matched_schemes: tuple[MatchedSchemeSummary, ...]
    indicators: tuple[VerificationIndicator, ...]
    suspicious_phrases: tuple[SuspiciousPhraseFinding, ...]
    urls: tuple[UrlFinding, ...]
    suspicious_urls: tuple[UrlFinding, ...]
    claim_checks: tuple[ClaimComparisonFinding, ...]
    official_sources: tuple[GroundedSource, ...]
    recommended_actions: tuple[str, ...]
    disclaimer: str
    highlighted_terms: tuple[str, ...] = ()
    classifier_assessment: ClassifierAssessment | None = None
