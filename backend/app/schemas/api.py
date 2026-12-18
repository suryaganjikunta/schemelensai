from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.ai import sanitize_user_question
from app.eligibility.enums import EligibilityOutcome, RuleEvaluationStatus
from app.models.enums import GovernmentLevel, ReviewStatus, VerificationStatus
from app.verification import (
    ClaimCheckStatus,
    IndicatorSeverity,
    MessageChannel,
    UrlTrustStatus,
    VerificationVerdict,
    sanitize_forwarded_message,
)


class LocalizedTextResponse(BaseModel):
    en: str
    te: str | None = None


class CategorySummaryResponse(BaseModel):
    slug: str
    name: LocalizedTextResponse


class CategoryResponse(BaseModel):
    slug: str
    name: LocalizedTextResponse
    description: LocalizedTextResponse | None = None
    scheme_count: int


class CategoryListResponse(BaseModel):
    items: list[CategoryResponse]
    total: int


class SourceResponse(BaseModel):
    source_key: str
    title: str
    url: str
    authority: str
    document_type: str
    published_date: date | None = None
    accessed_at: date
    notes: str | None = None


class EligibilityRuleResponse(BaseModel):
    rule_key: str
    field_name: str
    operator: str
    rule_value: dict[str, Any]
    description: LocalizedTextResponse
    is_mandatory: bool
    is_exclusion: bool
    review_status: ReviewStatus
    source_excerpt: str | None = None
    source_key: str


class RequiredDocumentResponse(BaseModel):
    document_key: str
    name: LocalizedTextResponse
    description: LocalizedTextResponse | None = None
    is_mandatory: bool
    review_status: ReviewStatus
    source_key: str


class SchemeSummaryResponse(BaseModel):
    slug: str
    name: LocalizedTextResponse
    short_description: LocalizedTextResponse
    category: CategorySummaryResponse
    government_level: GovernmentLevel
    state_code: str | None = None
    official_url: str | None = None
    verification_status: VerificationStatus
    last_verified_at: datetime | None = None
    is_active: bool
    sources_count: int
    verified_rules_count: int
    unverified_rules_count: int


class SchemeListResponse(BaseModel):
    items: list[SchemeSummaryResponse]
    total: int
    limit: int
    offset: int


class SchemeDetailResponse(BaseModel):
    slug: str
    name: LocalizedTextResponse
    short_description: LocalizedTextResponse
    benefit_summary: LocalizedTextResponse | None = None
    department: LocalizedTextResponse
    category: CategorySummaryResponse
    government_level: GovernmentLevel
    state_code: str | None = None
    official_url: str | None = None
    verification_status: VerificationStatus
    last_verified_at: datetime | None = None
    is_active: bool
    required_fields: list[str]
    sources: list[SourceResponse]
    eligibility_rules: list[EligibilityRuleResponse]
    required_documents: list[RequiredDocumentResponse]


class EligibilityCheckRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fields: dict[str, Any] = Field(default_factory=dict)
    document_fields: dict[str, Any] = Field(default_factory=dict)
    exemptions: list[str] = Field(default_factory=list)
    verified_exemptions: list[str] = Field(default_factory=list)
    language: Literal["en", "te"] = "en"


class ConflictResponse(BaseModel):
    fields: list[str]
    reason: str
    values: dict[str, str]


class RuleEvaluationResponse(BaseModel):
    """Per-rule evaluation output exposed via HTTP (raw applicant_value intentionally omitted)."""

    rule_key: str
    field_name: str
    operator: str
    is_mandatory: bool
    is_exclusion: bool
    review_status: ReviewStatus
    status: RuleEvaluationStatus
    explanation: str
    source_excerpt: str | None = None
    source: SourceResponse


class EligibilityAssessmentResponse(BaseModel):
    scheme_slug: str
    scheme_name: str
    government_level: GovernmentLevel
    state_code: str | None = None
    scheme_verification_status: VerificationStatus
    last_verified_at: datetime | None = None
    official_url: str | None = None
    benefit_summary: LocalizedTextResponse | None = None
    required_documents: list[RequiredDocumentResponse] = Field(default_factory=list)
    outcome: EligibilityOutcome
    is_definitive: bool
    summary: str
    disclaimer: str
    required_fields: list[str]
    missing_fields: list[str]
    conflicts: list[ConflictResponse]
    rule_results: list[RuleEvaluationResponse]
    verified_rules_count: int
    unverified_rules_count: int
    sources: list[SourceResponse]


class AssistantStatusResponse(BaseModel):
    """Availability and mode metadata for the grounded AI assistant (no secrets exposed)."""

    available: bool
    configured_provider: Literal["fallback", "ollama", "openai_compatible", "gemini"]
    llm_enabled: bool
    fallback_only: bool
    supported_languages: list[Literal["en", "te"]]


class SchemeExplainRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    language: Literal["en", "te"] = "en"
    focus: Literal["overview", "benefits", "documents", "rules"] = "overview"


class ExplainedDocumentResponse(BaseModel):
    document_key: str
    name: LocalizedTextResponse
    description: LocalizedTextResponse | None = None
    is_mandatory: bool
    review_status: ReviewStatus
    source_key: str


class SchemeExplanationResponse(BaseModel):
    scheme_slug: str
    scheme_name: str
    verification_status: VerificationStatus
    language: Literal["en", "te"]
    mode: Literal["AI_GENERATED", "GROUNDED_FALLBACK", "ELIGIBILITY_REDIRECT"]
    simple_summary: str
    key_benefits: list[str]
    verified_requirements: list[str]
    unverified_items: list[str]
    required_documents: list[ExplainedDocumentResponse]
    sources: list[SourceResponse]
    eligibility_checker_path: str
    disclaimer: str
    fallback_notice: str | None = None


class AssistantAskRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(min_length=3, max_length=500)
    scheme_slug: str | None = Field(default=None, min_length=1, max_length=150)
    language: Literal["en", "te"] = "en"

    @field_validator("question")
    @classmethod
    def validate_and_sanitize_question(cls, value: str) -> str:
        return sanitize_user_question(value)

    @field_validator("scheme_slug", mode="before")
    @classmethod
    def normalize_scheme_slug(cls, value: object) -> object:
        if isinstance(value, str):
            cleaned = value.strip()
            return cleaned if cleaned else None
        return value


class MatchedSchemeSummaryResponse(BaseModel):
    slug: str
    name: LocalizedTextResponse
    verification_status: VerificationStatus


class AssistantResponse(BaseModel):
    answer: str
    mode: Literal["AI_GENERATED", "GROUNDED_FALLBACK", "ELIGIBILITY_REDIRECT"]
    language: Literal["en", "te"]
    matched_schemes: list[MatchedSchemeSummaryResponse]
    redirect_to_eligibility_checker: bool
    eligibility_checker_paths: list[str]
    verified_facts_used: list[str]
    unverified_warnings: list[str]
    sources: list[SourceResponse]
    disclaimer: str
    fallback_notice: str | None = None


class MessageVerifyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message: str = Field(min_length=10, max_length=4000)
    channel: MessageChannel = MessageChannel.WHATSAPP
    language: Literal["en", "te"] = "en"
    scheme_slug: str | None = Field(default=None, min_length=1, max_length=150)

    @field_validator("message")
    @classmethod
    def validate_and_sanitize_message(cls, value: str) -> str:
        return sanitize_forwarded_message(value)

    @field_validator("scheme_slug", mode="before")
    @classmethod
    def normalize_verify_scheme_slug(cls, value: object) -> object:
        if isinstance(value, str):
            cleaned = value.strip()
            return cleaned if cleaned else None
        return value


class VerificationIndicatorResponse(BaseModel):
    code: str
    severity: IndicatorSeverity
    title: str
    detail: str


class SuspiciousPhraseResponse(BaseModel):
    code: str
    category: str
    severity: IndicatorSeverity
    matched_phrase: str
    snippet: str
    reason: str


class UrlCheckResponse(BaseModel):
    url: str
    host: str
    status: UrlTrustStatus
    matched_scheme_slug: str | None = None
    official_url: str | None = None
    reason: str
    is_suspicious: bool


class ClaimCheckResponse(BaseModel):
    claim_type: str
    claimed_text: str
    status: ClaimCheckStatus
    expected_summary: str | None = None
    source_key: str | None = None
    reason: str


class MatchedVerifiedSchemeResponse(BaseModel):
    slug: str
    name: LocalizedTextResponse
    verification_status: VerificationStatus
    official_url: str | None = None


class ClassifierAssessmentResponse(BaseModel):
    predicted_label: str
    confidence: float = Field(..., ge=0.0, le=1.0)
    probabilities: dict[str, float]
    top_risk_terms: list[str]
    train_sample_count: int = Field(..., ge=1)


class MessageVerifyResponse(BaseModel):
    verdict: VerificationVerdict
    basis_note: str
    summary: str
    channel: MessageChannel
    language: Literal["en", "te"]
    matched_schemes: list[MatchedVerifiedSchemeResponse]
    indicators: list[VerificationIndicatorResponse]
    suspicious_phrases: list[SuspiciousPhraseResponse]
    urls: list[UrlCheckResponse]
    suspicious_urls: list[UrlCheckResponse]
    claim_checks: list[ClaimCheckResponse]
    official_sources: list[SourceResponse]
    recommended_actions: list[str]
    disclaimer: str
    highlighted_terms: list[str] = Field(default_factory=list)
    classifier_assessment: ClassifierAssessmentResponse | None = None
