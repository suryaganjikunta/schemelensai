"""Service layer bridging POST /api/v1/verify and reusable R1 message verification."""

from __future__ import annotations

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.ai import GroundedSource
from app.models import VerificationEvent
from app.models.enums import VerificationStatus
from app.security.audit import scrub_log_text
from app.schemas.api import (
    ClaimCheckResponse,
    ClassifierAssessmentResponse,
    EvidenceBreakdownResponse,
    HighlightSpanResponse,
    LocalizedTextResponse,
    MatchedVerifiedSchemeResponse,
    MessageVerifyRequest,
    MessageVerifyResponse,
    OcrExtractionMetadataResponse,
    RiskBreakdownResponse,
    ScreenshotVerifyResponse,
    SourceResponse,
    SuspiciousPhraseResponse,
    TelegramWebhookReplyResponse,
    UrlCheckResponse,
    VerificationIndicatorResponse,
)
from app.verification import (
    MessageChannel,
    MessageVerificationResult,
    OcrEngine,
    UrlFinding,
    handle_telegram_update,
    preprocess_ocr_text,
    redact_sensitive_text,
    validate_uploaded_image,
    verify_forwarded_message,
)
from app.verification.ocr_pipeline import DEFAULT_MAX_SCREENSHOT_BYTES
from app.verification.types import VerificationLanguage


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


def _to_verify_response(result: MessageVerificationResult) -> MessageVerifyResponse:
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
                model_name=result.classifier_assessment.model_name,
                calibration_note=result.classifier_assessment.calibration_note,
            )
            if result.classifier_assessment is not None
            else None
        ),
        risk_score=result.risk_score,
        confidence_level=result.confidence_level,
        confidence_reason=result.confidence_reason,
        risk_breakdown=(
            RiskBreakdownResponse(
                url_risk=result.risk_breakdown.url_risk,
                phrase_risk=result.risk_breakdown.phrase_risk,
                claim_risk=result.risk_breakdown.claim_risk,
                classifier_risk=result.risk_breakdown.classifier_risk,
                total_risk=result.risk_breakdown.total_risk,
                note=result.risk_breakdown.note,
            )
            if result.risk_breakdown is not None
            else None
        ),
        analyzed_text=result.analyzed_text,
        span_reference=result.span_reference,
        highlight_spans=[
            HighlightSpanResponse(
                start=sp.start,
                end=sp.end,
                text=sp.text,
                code=sp.code,
                category=sp.category,
                severity=sp.severity,
                reason=sp.reason,
            )
            for sp in result.highlight_spans
        ],
        evidence_breakdown=(
            EvidenceBreakdownResponse(
                detected_evidence=list(result.evidence_breakdown.detected_evidence),
                inferred_risk=list(result.evidence_breakdown.inferred_risk),
                missing_evidence=list(result.evidence_breakdown.missing_evidence),
                uncertainty_notes=list(result.evidence_breakdown.uncertainty_notes),
                score_interpretation=result.evidence_breakdown.score_interpretation,
            )
            if result.evidence_breakdown is not None
            else None
        ),
    )


def _record_verification_event(session: Session, result: MessageVerificationResult) -> None:
    """Persist an anonymized, PII-redacted verification telemetry record safely."""
    try:
        safe_excerpt = scrub_log_text(redact_sensitive_text(result.analyzed_text or ""))[:280]
        safe_summary = scrub_log_text(redact_sensitive_text(result.summary or ""))[:400]
        categories = sorted({p.category for p in result.suspicious_phrases if p.category})
        if result.suspicious_urls and "SUSPICIOUS_URL" not in categories:
            categories.append("SUSPICIOUS_URL")
            categories.sort()
        event_row = VerificationEvent(
            channel=result.channel.value,
            language=result.language,
            verdict=result.verdict.value,
            risk_score=int(result.risk_score),
            confidence_level=result.confidence_level.value,
            matched_scheme_slug=result.matched_schemes[0].slug if result.matched_schemes else None,
            redacted_excerpt=safe_excerpt or "[redacted]",
            explanation_summary=safe_summary,
            risk_categories_json=categories[:20],
        )
        session.add(event_row)
        session.commit()
    except SQLAlchemyError:
        session.rollback()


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
    _record_verification_event(session, result)
    return _to_verify_response(result)


def verify_screenshot_bytes(
    session: Session,
    image_bytes: bytes,
    *,
    ocr_engine: OcrEngine,
    content_type: str | None = None,
    filename: str | None = None,
    language: VerificationLanguage = "en",
    scheme_slug: str | None = None,
    max_upload_bytes: int = DEFAULT_MAX_SCREENSHOT_BYTES,
) -> ScreenshotVerifyResponse:
    """Validate screenshot bytes, run OCR + noise cleanup, redact PII, and verify extracted text."""
    validated = validate_uploaded_image(
        image_bytes,
        content_type=content_type,
        filename=filename,
        max_bytes=max_upload_bytes,
    )
    extraction = ocr_engine.extract_text(validated, language=language)
    prep = preprocess_ocr_text(extraction.raw_text)

    result = verify_forwarded_message(
        session,
        prep.normalized_ocr_text,
        channel=MessageChannel.OCR_TEXT,
        language=language,
        scheme_slug=scheme_slug,
    )
    _record_verification_event(session, result)

    return ScreenshotVerifyResponse(
        ocr=OcrExtractionMetadataResponse(
            engine=extraction.engine_name,
            image_media_type=validated.media_type,
            image_width=validated.width,
            image_height=validated.height,
            image_size_bytes=validated.size_bytes,
            raw_ocr_text=redact_sensitive_text(prep.raw_ocr_text),
            normalized_ocr_text=redact_sensitive_text(prep.normalized_ocr_text),
            removed_chrome_lines=[redact_sensitive_text(line) for line in prep.removed_chrome_lines],
            repairs_applied=list(prep.repairs_applied),
            warnings=list(extraction.warnings),
            detected_languages=list(extraction.detected_languages),
            ocr_duration_ms=extraction.duration_ms,
        ),
        verification=_to_verify_response(result),
    )


def verify_telegram_webhook_update(
    session: Session,
    update_payload: dict[str, object],
    *,
    ocr_engine: OcrEngine | None = None,
    image_fetcher=None,
    max_upload_bytes: int = DEFAULT_MAX_SCREENSHOT_BYTES,
) -> TelegramWebhookReplyResponse:
    """Process a verified Telegram webhook update (text or image) without network calls unless fetcher passed."""
    bot_reply = handle_telegram_update(
        session,
        update_payload,
        ocr_engine=ocr_engine,
        image_fetcher=image_fetcher,
        max_upload_bytes=max_upload_bytes,
    )
    return TelegramWebhookReplyResponse(
        platform="telegram",
        action=bot_reply.action,
        chat_id=bot_reply.chat_id,
        reply_to_message_id=bot_reply.reply_to_message_id,
        language=bot_reply.language,
        reply_text=bot_reply.reply_text,
        verdict=bot_reply.verification.verdict if bot_reply.verification is not None else None,
        risk_score=bot_reply.verification.risk_score if bot_reply.verification is not None else None,
        confidence_level=(
            bot_reply.verification.confidence_level if bot_reply.verification is not None else None
        ),
        ocr_used=bot_reply.ocr_used,
    )
