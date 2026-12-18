from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.eligibility.enums import EligibilityOutcome, RuleEvaluationStatus
from app.models.enums import GovernmentLevel, ReviewStatus, VerificationStatus


class ApplicantData(BaseModel):
    """Validated applicant payload submitted for deterministic eligibility evaluation."""

    model_config = ConfigDict(extra="forbid")

    fields: dict[str, Any] = Field(default_factory=dict)
    document_fields: dict[str, Any] = Field(default_factory=dict)
    exemptions: list[str] = Field(default_factory=list)
    verified_exemptions: list[str] = Field(default_factory=list)
    language: Literal["en", "te"] = "en"


class SourceReference(BaseModel):
    """Official government source metadata attached to schemes and rules."""

    source_key: str
    title: str
    url: str
    authority: str
    document_type: str
    published_date: date | None = None
    accessed_at: date
    notes: str | None = None


class LoadedRule(BaseModel):
    """Normalized scheme eligibility rule ready for deterministic evaluation."""

    rule_key: str
    field_name: str
    # Kept as str so unknown operators are caught safely and routed to MANUAL_REVIEW.
    operator: str
    rule_value: dict[str, Any]
    description: dict[str, Any]
    is_mandatory: bool = True
    is_exclusion: bool = False
    review_status: ReviewStatus
    source_excerpt: str | None = None
    source: SourceReference


class LoadedScheme(BaseModel):
    """Normalized government scheme ready for deterministic evaluation."""

    slug: str
    name: dict[str, Any]
    government_level: GovernmentLevel
    state_code: str | None = None
    verification_status: VerificationStatus
    last_verified_at: datetime | None = None
    is_active: bool = True
    official_url: str | None = None
    sources: list[SourceReference] = Field(default_factory=list)
    eligibility_rules: list[LoadedRule] = Field(default_factory=list)


class DataConflict(BaseModel):
    """Contradiction detected between declared fields or declared vs. document values."""

    fields: list[str]
    reason: str
    values: dict[str, Any]


class RuleEvaluationResult(BaseModel):
    """Per-rule deterministic evaluation outcome with explanation and source citation."""

    rule_key: str
    field_name: str
    operator: str
    is_mandatory: bool
    is_exclusion: bool
    review_status: ReviewStatus
    status: RuleEvaluationStatus
    applicant_value: Any | None = None
    explanation: str
    source_excerpt: str | None = None
    source: SourceReference


class EligibilityEvaluationResult(BaseModel):
    """Complete, explainable eligibility evaluation output for one scheme."""

    scheme_slug: str
    scheme_name: str
    government_level: GovernmentLevel
    state_code: str | None = None
    scheme_verification_status: VerificationStatus
    last_verified_at: datetime | None = None
    official_url: str | None = None
    outcome: EligibilityOutcome
    is_definitive: bool
    summary: str
    disclaimer: str
    required_fields: list[str]
    missing_fields: list[str]
    conflicts: list[DataConflict]
    rule_results: list[RuleEvaluationResult]
    verified_rules_count: int
    unverified_rules_count: int
    sources: list[SourceReference]
