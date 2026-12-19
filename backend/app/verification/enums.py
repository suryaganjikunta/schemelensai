"""Enumerations for forwarded government scheme message verification (R1)."""

from enum import StrEnum


class VerificationVerdict(StrEnum):
    LIKELY_GENUINE = "LIKELY_GENUINE"
    MISLEADING = "MISLEADING"
    LIKELY_FAKE = "LIKELY_FAKE"
    UNKNOWN_NEEDS_REVIEW = "UNKNOWN_NEEDS_REVIEW"


class IndicatorSeverity(StrEnum):
    POSITIVE = "POSITIVE"
    WARNING = "WARNING"
    CRITICAL = "CRITICAL"


class UrlTrustStatus(StrEnum):
    OFFICIAL_MATCHED = "OFFICIAL_MATCHED"
    OFFICIAL_GOV_DOMAIN = "OFFICIAL_GOV_DOMAIN"
    URL_SHORTENER = "URL_SHORTENER"
    SUSPICIOUS_DOMAIN = "SUSPICIOUS_DOMAIN"
    UNVERIFIED_EXTERNAL = "UNVERIFIED_EXTERNAL"


class ClaimCheckStatus(StrEnum):
    SUPPORTED = "SUPPORTED"
    CONTRADICTED = "CONTRADICTED"
    UNVERIFIED = "UNVERIFIED"


class MessageChannel(StrEnum):
    WHATSAPP = "WHATSAPP"
    TELEGRAM = "TELEGRAM"
    OCR_TEXT = "OCR_TEXT"
    WEB_PASTE = "WEB_PASTE"
    OTHER = "OTHER"


class ConfidenceLevel(StrEnum):
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"
