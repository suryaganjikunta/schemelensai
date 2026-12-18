"""Reusable forwarded-message verification engine (API, OCR, and messaging bots)."""

from app.verification.classifier import ClassifierPrediction, SchemeMessageClassifier, get_default_classifier
from app.verification.dataset import LabeledDataset, load_labeled_dataset, stratified_train_test_split
from app.verification.enums import (
    ClaimCheckStatus,
    IndicatorSeverity,
    MessageChannel,
    UrlTrustStatus,
    VerificationVerdict,
)
from app.verification.types import (
    ClaimComparisonFinding,
    ClassifierAssessment,
    MatchedSchemeSummary,
    MessageVerificationResult,
    SuspiciousPhraseFinding,
    UrlFinding,
    VerificationIndicator,
)
from app.verification.verifier import (
    SchemeNotFoundError,
    sanitize_forwarded_message,
    verify_forwarded_message,
)

__all__ = [
    "ClaimCheckStatus",
    "ClaimComparisonFinding",
    "ClassifierAssessment",
    "ClassifierPrediction",
    "IndicatorSeverity",
    "LabeledDataset",
    "MatchedSchemeSummary",
    "MessageChannel",
    "MessageVerificationResult",
    "SchemeMessageClassifier",
    "SchemeNotFoundError",
    "SuspiciousPhraseFinding",
    "UrlFinding",
    "UrlTrustStatus",
    "VerificationIndicator",
    "VerificationVerdict",
    "get_default_classifier",
    "load_labeled_dataset",
    "sanitize_forwarded_message",
    "stratified_train_test_split",
    "verify_forwarded_message",
]
