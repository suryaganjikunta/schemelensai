"""Service layer bridging POST /api/v1/verify and reusable R1 message verification."""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.ai import GroundedSource
from app.models.enums import VerificationStatus
from app.schemas.api import (
    ClaimCheckResponse,
    ClassifierAssessmentResponse,
    LocalizedTextResponse,
    MatchedVerifiedSchemeResponse,
    MessageVerifyRequest,
    MessageVerifyResponse,
    SourceResponse,
    SuspiciousPhraseResponse,
    UrlCheckResponse,
    VerificationIndicatorResponse,
)
from app.verification import UrlFinding, verify_forwarded_message


def _to_source_response(src: GroundedSource) -> SourceResponse:
    return SourceResponse(
        source_key=src.source_key,
        title=src.title,
        url=src.url,
        authority=src.authority,
        document_type=src.document_type,
        published_date=src.published_date,
        accessed_at=src.accessed_at,
        notes=src.notes,
    )


def _to_url_response(item: UrlFinding) -> UrlCheckResponse:
    return UrlCheckResponse(
        url=item.url,
        host=item.host,
        status=item.status,
        matched_scheme_slug=item.matched_scheme_slug,
        official_url=item.official_url,
        reason=item.reason,
        is_suspicious=item.is_suspicious,
    )


def verify_message(
    session: Session,
    payload: MessageVerifyRequest,
) -> MessageVerifyResponse:
    """Verify a forwarded scheme message deterministically against database records."""
    result = verify_forwarded_message(
        session,
        payload.message,
        channel=payload.channel,
        language=payload.language,
        scheme_slug=payload.scheme_slug,
    )

    return MessageVerifyResponse(
        verdict=result.verdict,
        basis_note=result.basis_note,
        summary=result.summary,
        channel=result.channel,
        language=result.language,
        matched_schemes=[
            MatchedVerifiedSchemeResponse(
                slug=s.slug,
                name=LocalizedTextResponse(en=s.name_en, te=s.name_te),
                verification_status=VerificationStatus(s.verification_status),
                official_url=s.official_url,
            )
            for s in result.matched_schemes
        ],
        indicators=[
            VerificationIndicatorResponse(
                code=ind.code,
                severity=ind.severity,
                title=ind.title,
                detail=ind.detail,
            )
            for ind in result.indicators
        ],
        suspicious_phrases=[
            SuspiciousPhraseResponse(
                code=phrase.code,
                category=phrase.category,
                severity=phrase.severity,
                matched_phrase=phrase.matched_phrase,
                snippet=phrase.snippet,
                reason=phrase.reason,
            )
            for phrase in result.suspicious_phrases
        ],
        urls=[_to_url_response(item) for item in result.urls],
        suspicious_urls=[_to_url_response(item) for item in result.suspicious_urls],
        claim_checks=[
            ClaimCheckResponse(
                claim_type=claim.claim_type,
                claimed_text=claim.claimed_text,
                status=claim.status,
                expected_summary=claim.expected_summary,
                source_key=claim.source_key,
                reason=claim.reason,
            )
            for claim in result.claim_checks
        ],
        official_sources=[_to_source_response(src) for src in result.official_sources],
        recommended_actions=list(result.recommended_actions),
        disclaimer=result.disclaimer,
        highlighted_terms=list(result.highlighted_terms),
        classifier_assessment=(
            ClassifierAssessmentResponse(
                predicted_label=result.classifier_assessment.predicted_label,
                confidence=result.classifier_assessment.confidence,
                probabilities=dict(result.classifier_assessment.probabilities),
                top_risk_terms=list(result.classifier_assessment.top_risk_terms),
                train_sample_count=result.classifier_assessment.train_sample_count,
            )
            if result.classifier_assessment is not None
            else None
        ),
    )
