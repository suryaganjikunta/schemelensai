from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.eligibility.enums import EligibilityOutcome, RuleEvaluationStatus
from app.models.enums import GovernmentLevel, ReviewStatus, VerificationStatus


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
