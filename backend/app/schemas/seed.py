from datetime import date, datetime
from typing import Any
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.enums import GovernmentLevel, ReviewStatus, RuleOperator, VerificationStatus


def _is_valid_http_url(url: str) -> bool:
    cleaned = url.strip()
    if not cleaned or any(ch.isspace() for ch in cleaned):
        return False
    parsed = urlparse(cleaned)
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc) and bool(parsed.hostname)


class LocalizedTextSchema(BaseModel):
    """Multilingual text supporting English (required) and Telugu (optional until verified)."""

    model_config = ConfigDict(extra="forbid")

    en: str = Field(min_length=1)
    te: str | None = None

    @field_validator("en")
    @classmethod
    def strip_en(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("English text must not be blank")
        return cleaned

    @field_validator("te")
    @classmethod
    def strip_te(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class CategorySeed(BaseModel):
    model_config = ConfigDict(extra="forbid")

    slug: str = Field(min_length=1, max_length=100)
    name: LocalizedTextSchema
    description: LocalizedTextSchema | None = None


class SchemeSourceSeed(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_key: str = Field(min_length=1, max_length=100)
    title: str = Field(min_length=1, max_length=300)
    url: str = Field(min_length=1, max_length=1000)
    authority: str = Field(min_length=1, max_length=250)
    document_type: str = Field(min_length=1, max_length=50)
    published_date: date | None = None
    accessed_at: date
    notes: str | None = None

    @field_validator("url")
    @classmethod
    def validate_url(cls, value: str) -> str:
        cleaned = value.strip()
        if not _is_valid_http_url(cleaned):
            raise ValueError("Source URL must be a valid http:// or https:// URL with a hostname")
        return cleaned


class EligibilityRuleSeed(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rule_key: str = Field(min_length=1, max_length=100)
    source_key: str = Field(min_length=1, max_length=100)
    field_name: str = Field(min_length=1, max_length=100)
    operator: RuleOperator
    rule_value: dict[str, Any]
    description: LocalizedTextSchema
    is_mandatory: bool = True
    is_exclusion: bool = False
    review_status: ReviewStatus = ReviewStatus.NEEDS_REVIEW
    source_excerpt: str | None = None


class RequiredDocumentSeed(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_key: str = Field(min_length=1, max_length=100)
    source_key: str = Field(min_length=1, max_length=100)
    name: LocalizedTextSchema
    description: LocalizedTextSchema | None = None
    is_mandatory: bool = True
    review_status: ReviewStatus = ReviewStatus.NEEDS_REVIEW


class SchemeSeed(BaseModel):
    model_config = ConfigDict(extra="forbid")

    slug: str = Field(min_length=1, max_length=150)
    category_slug: str = Field(min_length=1, max_length=100)
    government_level: GovernmentLevel
    state_code: str | None = Field(default=None, max_length=10)
    department: LocalizedTextSchema
    name: LocalizedTextSchema
    short_description: LocalizedTextSchema
    benefit_summary: LocalizedTextSchema | None = None
    application_process: LocalizedTextSchema | None = None
    application_url: str | None = Field(default=None, max_length=500)
    official_url: str | None = Field(default=None, max_length=500)
    verification_status: VerificationStatus = VerificationStatus.UNVERIFIED
    last_verified_at: datetime | None = None
    is_active: bool = True
    sources: list[SchemeSourceSeed] = Field(min_length=1)
    eligibility_rules: list[EligibilityRuleSeed] = Field(default_factory=list)
    required_documents: list[RequiredDocumentSeed] = Field(default_factory=list)

    @field_validator("official_url", "application_url")
    @classmethod
    def validate_official_url(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            return None
        if not _is_valid_http_url(cleaned):
            raise ValueError("official_url must be a valid http:// or https:// URL with a hostname")
        return cleaned

    @model_validator(mode="after")
    def validate_integrity(self) -> "SchemeSeed":
        if self.government_level == GovernmentLevel.CENTRAL and self.state_code is not None:
            raise ValueError("Central schemes must not set state_code")
        if self.government_level == GovernmentLevel.STATE and not self.state_code:
            raise ValueError("State schemes must set state_code")

        source_keys = [s.source_key for s in self.sources]
        if len(source_keys) != len(set(source_keys)):
            raise ValueError(f"Duplicate source_key in scheme '{self.slug}'")
        valid_sources = set(source_keys)

        rule_keys = [r.rule_key for r in self.eligibility_rules]
        if len(rule_keys) != len(set(rule_keys)):
            raise ValueError(f"Duplicate rule_key in scheme '{self.slug}'")
        for rule in self.eligibility_rules:
            if rule.source_key not in valid_sources:
                raise ValueError(
                    f"Rule '{rule.rule_key}' references unknown source_key '{rule.source_key}'"
                )

        doc_keys = [d.document_key for d in self.required_documents]
        if len(doc_keys) != len(set(doc_keys)):
            raise ValueError(f"Duplicate document_key in scheme '{self.slug}'")
        for doc in self.required_documents:
            if doc.source_key not in valid_sources:
                raise ValueError(
                    f"Document '{doc.document_key}' references unknown source_key '{doc.source_key}'"
                )

        return self
