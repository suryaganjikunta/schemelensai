import re
import uuid
from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.ai import sanitize_user_question
from app.core.config import is_safe_external_url
from app.eligibility.enums import EligibilityOutcome, RuleEvaluationStatus
from app.models.enums import GovernmentLevel, ReviewStatus, UserRole, VerificationStatus
from app.security.passwords import validate_password_strength
from app.verification import (
    ClaimCheckStatus,
    ConfidenceLevel,
    IndicatorSeverity,
    MessageChannel,
    UrlTrustStatus,
    VerificationVerdict,
    sanitize_forwarded_message,
)


class LocalizedTextResponse(BaseModel):
    en: str
    te: str | None = None
    hi: str | None = None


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
    application_process: LocalizedTextResponse | None = None
    application_url: str | None = None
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


class AlternativeSchemeResponse(BaseModel):
    """Alternative government scheme suggested when an applicant is not eligible for a target scheme."""

    slug: str
    name: LocalizedTextResponse
    category_slug: str
    government_level: GovernmentLevel
    state_code: str | None = None
    verification_status: VerificationStatus
    outcome: EligibilityOutcome
    benefit_summary: LocalizedTextResponse | None = None
    official_url: str | None = None
    reason: str
    checker_path: str


class EligibilityAssessmentResponse(BaseModel):
    scheme_slug: str
    scheme_name: str
    government_level: GovernmentLevel
    state_code: str | None = None
    scheme_verification_status: VerificationStatus
    last_verified_at: datetime | None = None
    official_url: str | None = None
    application_url: str | None = None
    benefit_summary: LocalizedTextResponse | None = None
    application_process: LocalizedTextResponse | None = None
    required_documents: list[RequiredDocumentResponse] = Field(default_factory=list)
    alternative_schemes: list[AlternativeSchemeResponse] = Field(default_factory=list)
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
    supported_languages: list[Literal["en", "te", "hi"]]


class SchemeExplainRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    language: Literal["en", "te", "hi"] = "en"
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
    language: Literal["en", "te", "hi"]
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
    language: Literal["en", "te", "hi"] = "en"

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
    language: Literal["en", "te", "hi"]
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
    language: Literal["en", "te", "hi"] = "en"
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
    model_name: str = ""
    calibration_note: str = ""


class EvidenceBreakdownResponse(BaseModel):
    detected_evidence: list[str] = Field(default_factory=list)
    inferred_risk: list[str] = Field(default_factory=list)
    missing_evidence: list[str] = Field(default_factory=list)
    uncertainty_notes: list[str] = Field(default_factory=list)
    score_interpretation: str = ""


class RiskBreakdownResponse(BaseModel):
    url_risk: int = Field(..., ge=0, le=45)
    phrase_risk: int = Field(..., ge=0, le=45)
    claim_risk: int = Field(..., ge=0, le=35)
    classifier_risk: int = Field(..., ge=0, le=15)
    total_risk: int = Field(..., ge=0, le=100)
    note: str


class HighlightSpanResponse(BaseModel):
    start: int = Field(..., ge=0)
    end: int = Field(..., ge=0)
    text: str
    code: str
    category: str
    severity: IndicatorSeverity
    reason: str


class MessageVerifyResponse(BaseModel):
    verdict: VerificationVerdict
    basis_note: str
    summary: str
    channel: MessageChannel
    language: Literal["en", "te", "hi"]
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
    risk_score: int = Field(default=0, ge=0, le=100)
    confidence_level: ConfidenceLevel = ConfidenceLevel.LOW
    confidence_reason: str = ""
    risk_breakdown: RiskBreakdownResponse | None = None
    analyzed_text: str = ""
    span_reference: Literal["redacted_normalized_text"] = "redacted_normalized_text"
    highlight_spans: list[HighlightSpanResponse] = Field(default_factory=list)
    evidence_breakdown: EvidenceBreakdownResponse | None = None


class ScreenshotVerifyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    image_base64: str = Field(..., min_length=16, max_length=14_500_000)
    filename: str | None = Field(default=None, max_length=255)
    content_type: str | None = Field(default=None, max_length=100)
    language: Literal["en", "te", "hi"] = "en"
    scheme_slug: str | None = Field(default=None, min_length=1, max_length=150)

    @field_validator("scheme_slug", "filename", "content_type", mode="before")
    @classmethod
    def normalize_optional_screenshot_fields(cls, value: object) -> object:
        if isinstance(value, str):
            cleaned = value.strip()
            return cleaned if cleaned else None
        return value


class OcrCapabilityResponse(BaseModel):
    available: bool
    engine: str
    supported_formats: list[str]
    supported_languages: list[str]
    max_upload_bytes: int
    setup_hint: str | None = None
    ocr_ready: bool = False
    startup_prewarm_ms: float | None = None
    missing_languages: list[str] = Field(default_factory=list)


class OcrExtractionMetadataResponse(BaseModel):
    engine: str
    image_media_type: str
    image_width: int = Field(..., ge=1)
    image_height: int = Field(..., ge=1)
    image_size_bytes: int = Field(..., ge=1)
    raw_ocr_text: str
    normalized_ocr_text: str
    removed_chrome_lines: list[str] = Field(default_factory=list)
    repairs_applied: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    detected_languages: list[str] = Field(default_factory=list)
    ocr_duration_ms: float = 0.0


class ScreenshotVerifyResponse(BaseModel):
    ocr: OcrExtractionMetadataResponse
    verification: MessageVerifyResponse


class TelegramWebhookReplyResponse(BaseModel):
    platform: Literal["telegram"] = "telegram"
    action: Literal["verified", "help", "unsupported", "validation_error"]
    chat_id: str | None = None
    reply_to_message_id: str | None = None
    language: Literal["en", "te", "hi"]
    reply_text: str
    verdict: VerificationVerdict | None = None
    risk_score: int | None = None
    confidence_level: ConfidenceLevel | None = None
    ocr_used: bool = False
    outbound_delivery: Literal["not_attempted_local_mode", "sent", "duplicate_ignored", "delivery_failed"] = (
        "not_attempted_local_mode"
    )


_USERNAME_RE = re.compile(r"^[a-zA-Z0-9_.-]{3,32}$")
_EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,190}\.[^@\s]{2,24}$")


class UserRegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: str = Field(..., min_length=3, max_length=32)
    email: str = Field(..., min_length=5, max_length=255)
    password: str = Field(..., min_length=10, max_length=128)
    full_name: str | None = Field(default=None, max_length=120)

    @field_validator("username")
    @classmethod
    def validate_username(cls, value: str) -> str:
        cleaned = value.strip()
        if not _USERNAME_RE.fullmatch(cleaned):
            raise ValueError(
                "Username must be 3–32 characters using letters, digits, '.', '_', or '-'."
            )
        return cleaned.lower()

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if not _EMAIL_RE.fullmatch(cleaned):
            raise ValueError("Please provide a valid email address.")
        return cleaned

    @field_validator("password")
    @classmethod
    def check_password_strength(cls, value: str) -> str:
        return validate_password_strength(value)

    @field_validator("full_name", mode="before")
    @classmethod
    def clean_full_name(cls, value: object) -> object:
        if isinstance(value, str):
            cleaned = " ".join(value.split())
            if any(ord(ch) < 32 or ord(ch) == 127 for ch in cleaned):
                raise ValueError("Full name contains invalid characters.")
            return cleaned if cleaned else None
        return value


class UserLoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    identifier: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=1, max_length=128)

    @field_validator("identifier")
    @classmethod
    def clean_identifier(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if not cleaned or any(ord(ch) < 32 or ord(ch) == 127 for ch in cleaned):
            raise ValueError("Invalid login identifier.")
        return cleaned


class UserProfileResponse(BaseModel):
    id: uuid.UUID
    username: str
    email: str
    full_name: str | None = None
    role: UserRole
    is_active: bool
    last_login_at: datetime | None = None
    created_at: datetime


class AuthTokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int
    user: UserProfileResponse


class AuthLogoutResponse(BaseModel):
    revoked: bool
    message: str


class AdminOverviewResponse(BaseModel):
    total_users: int
    active_users: int
    admin_users: int
    citizen_users: int
    total_schemes: int
    schemes_by_verification_status: dict[str, int]
    total_audit_logs: int


class AdminUserListResponse(BaseModel):
    items: list[UserProfileResponse]
    total: int
    limit: int
    offset: int


class AdminUserStatusUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    is_active: bool


class AdminUserRoleUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: UserRole


class AdminSchemeVerificationUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    verification_status: VerificationStatus
    is_active: bool | None = None
    review_note: str | None = Field(default=None, max_length=250)

    @field_validator("review_note", mode="before")
    @classmethod
    def clean_review_note(cls, value: object) -> object:
        if isinstance(value, str):
            cleaned = " ".join(value.split())
            return cleaned if cleaned else None
        return value


class AdminAuditLogItemResponse(BaseModel):
    id: uuid.UUID
    admin_user_id: uuid.UUID
    admin_username: str | None = None
    action: str
    target_type: str | None = None
    target_id: str | None = None
    summary: str
    created_at: datetime


class AdminAuditLogListResponse(BaseModel):
    items: list[AdminAuditLogItemResponse]
    total: int
    limit: int
    offset: int


class UserProfileUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: str | None = Field(default=None, max_length=120)

    @field_validator("full_name", mode="before")
    @classmethod
    def clean_update_full_name(cls, value: object) -> object:
        if isinstance(value, str):
            cleaned = " ".join(value.split())
            if any(ord(ch) < 32 or ord(ch) == 127 for ch in cleaned):
                raise ValueError("Full name contains invalid characters.")
            return cleaned if cleaned else None
        return value


class CitizenBookmarkCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scheme_slug: str = Field(..., min_length=1, max_length=150)

    @field_validator("scheme_slug")
    @classmethod
    def clean_slug(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if not re.fullmatch(r"^[a-z0-9][a-z0-9-]{1,148}$", cleaned):
            raise ValueError("Invalid scheme slug format.")
        return cleaned


class CitizenBookmarkItemResponse(BaseModel):
    id: uuid.UUID
    scheme_slug: str
    created_at: datetime


class CitizenBookmarkListResponse(BaseModel):
    items: list[CitizenBookmarkItemResponse]
    total: int


class CitizenEligibilityRecordCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scheme_slug: str = Field(..., min_length=1, max_length=150)
    outcome: EligibilityOutcome
    is_definitive: bool
    summary: str = Field(..., min_length=1, max_length=500)
    verified_rules_count: int = Field(default=0, ge=0, le=500)
    unverified_rules_count: int = Field(default=0, ge=0, le=500)
    missing_fields: list[str] = Field(default_factory=list, max_length=100)

    @field_validator("scheme_slug")
    @classmethod
    def clean_record_slug(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if not re.fullmatch(r"^[a-z0-9][a-z0-9-]{1,148}$", cleaned):
            raise ValueError("Invalid scheme slug format.")
        return cleaned


class CitizenEligibilityRecordResponse(BaseModel):
    id: uuid.UUID
    scheme_slug: str
    outcome: str
    is_definitive: bool
    summary: str
    verified_rules_count: int
    unverified_rules_count: int
    missing_fields: list[str]
    created_at: datetime


class CitizenEligibilityRecordListResponse(BaseModel):
    items: list[CitizenEligibilityRecordResponse]
    total: int


class CitizenDataDeletionResponse(BaseModel):
    deleted_bookmarks: int
    deleted_eligibility_records: int
    message: str


class LocalizedTextInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    en: str = Field(..., min_length=1, max_length=2000)
    te: str | None = Field(default=None, max_length=2000)
    hi: str | None = Field(default=None, max_length=2000)


class AdminSchemeSourceInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_key: str = Field(..., min_length=2, max_length=100)
    title: str = Field(..., min_length=3, max_length=300)
    url: str = Field(..., min_length=8, max_length=1000)
    authority: str = Field(..., min_length=2, max_length=250)
    document_type: str = Field(default="PORTAL", min_length=2, max_length=50)
    published_date: date | None = None
    accessed_at: date
    notes: str | None = Field(default=None, max_length=1000)

    @field_validator("url")
    @classmethod
    def validate_source_url(cls, value: str) -> str:
        cleaned = value.strip()
        if not is_safe_external_url(cleaned, allow_private_hosts=False):
            raise ValueError("Source URL must be a valid public http(s) URL.")
        return cleaned


class AdminSchemeCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    slug: str = Field(..., min_length=3, max_length=140)
    category_slug: str = Field(..., min_length=2, max_length=100)
    government_level: GovernmentLevel
    state_code: str | None = Field(default=None, min_length=2, max_length=10)
    department: LocalizedTextInput
    name: LocalizedTextInput
    short_description: LocalizedTextInput
    benefit_summary: LocalizedTextInput | None = None
    application_process: LocalizedTextInput | None = None
    official_url: str | None = Field(default=None, max_length=500)
    application_url: str | None = Field(default=None, max_length=500)
    verification_status: VerificationStatus = VerificationStatus.UNVERIFIED
    is_active: bool = True
    sources: list[AdminSchemeSourceInput] = Field(..., min_length=1, max_length=20)

    @field_validator("slug")
    @classmethod
    def validate_scheme_slug(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if not re.fullmatch(r"^[a-z0-9][a-z0-9-]{2,140}$", cleaned):
            raise ValueError("Slug must use lowercase letters, digits, and hyphens only.")
        return cleaned

    @field_validator("official_url", "application_url")
    @classmethod
    def validate_public_url(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            return None
        if not is_safe_external_url(cleaned, allow_private_hosts=False):
            raise ValueError("URL must be a valid public http(s) URL.")
        return cleaned


class AdminSchemeUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category_slug: str | None = Field(default=None, min_length=2, max_length=100)
    government_level: GovernmentLevel | None = None
    state_code: str | None = Field(default=None, min_length=2, max_length=10)
    name: LocalizedTextInput | None = None
    short_description: LocalizedTextInput | None = None
    benefit_summary: LocalizedTextInput | None = None
    department: LocalizedTextInput | None = None
    application_process: LocalizedTextInput | None = None
    official_url: str | None = Field(default=None, max_length=500)
    application_url: str | None = Field(default=None, max_length=500)
    verification_status: VerificationStatus | None = None
    is_active: bool | None = None
    review_note: str | None = Field(default=None, max_length=250)
    add_source: AdminSchemeSourceInput | None = None

    @field_validator("official_url", "application_url")
    @classmethod
    def validate_update_public_url(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            return None
        if not is_safe_external_url(cleaned, allow_private_hosts=False):
            raise ValueError("URL must be a valid public http(s) URL.")
        return cleaned

    @field_validator("review_note", mode="before")
    @classmethod
    def clean_update_review_note(cls, value: object) -> object:
        if isinstance(value, str):
            cleaned = " ".join(value.split())
            return cleaned if cleaned else None
        return value


class SecurityAuditLogItemResponse(BaseModel):
    id: uuid.UUID
    timestamp: datetime
    actor_id: uuid.UUID | None = None
    actor_username: str | None = None
    actor_role: str
    action: str
    target_resource: str
    success: bool
    metadata_json: dict[str, Any]


class SecurityAuditLogListResponse(BaseModel):
    items: list[SecurityAuditLogItemResponse]
    total: int
    limit: int
    offset: int
