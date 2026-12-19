"""Service layer bridging FastAPI endpoints and the DB-grounded AI assistant."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai import (
    AIProvider,
    GroundedSource,
    run_grounded_question,
    run_scheme_explanation,
)
from app.core.config import Settings, settings
from app.models import Scheme
from app.models.enums import ReviewStatus, VerificationStatus
from app.schemas.api import (
    AssistantAskRequest,
    AssistantResponse,
    AssistantStatusResponse,
    ExplainedDocumentResponse,
    LocalizedTextResponse,
    MatchedSchemeSummaryResponse,
    SchemeExplainRequest,
    SchemeExplanationResponse,
    SourceResponse,
)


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


def _load_matched_scheme_summaries(
    session: Session,
    slugs: tuple[str, ...],
) -> list[MatchedSchemeSummaryResponse]:
    if not slugs:
        return []
    stmt = select(Scheme).where(Scheme.slug.in_(slugs)).order_by(Scheme.slug.asc())
    schemes = list(session.scalars(stmt).all())
    return [
        MatchedSchemeSummaryResponse(
            slug=scheme.slug,
            name=LocalizedTextResponse.model_validate(scheme.name),
            verification_status=VerificationStatus(scheme.verification_status),
        )
        for scheme in schemes
    ]


def get_assistant_status(app_settings: Settings = settings) -> AssistantStatusResponse:
    """Return safe public status of the AI assistant without exposing keys or upstream URLs."""
    provider = app_settings.ai_provider
    has_key = bool(
        app_settings.ai_api_key is not None
        and app_settings.ai_api_key.get_secret_value().strip()
    )

    if provider == "ollama":
        llm_enabled = True
    elif provider == "openai_compatible":
        llm_enabled = bool(app_settings.ai_base_url) and has_key
    elif provider == "gemini":
        llm_enabled = has_key
    else:
        llm_enabled = False

    return AssistantStatusResponse(
        available=True,
        configured_provider=provider,
        llm_enabled=llm_enabled,
        fallback_only=not llm_enabled,
        supported_languages=["en", "te", "hi"],
    )


def ask_assistant(
    session: Session,
    payload: AssistantAskRequest,
    *,
    app_settings: Settings = settings,
    provider: AIProvider | None = None,
) -> AssistantResponse:
    """Answer a citizen question strictly from DB records or redirect personal eligibility queries."""
    result = run_grounded_question(
        session,
        payload.question,
        scheme_slug=payload.scheme_slug,
        language=payload.language,
        app_settings=app_settings,
        provider=provider,
    )
    matched_schemes = _load_matched_scheme_summaries(session, result.matched_scheme_slugs)

    return AssistantResponse(
        answer=result.answer,
        mode=result.mode,
        language=result.language,
        matched_schemes=matched_schemes,
        redirect_to_eligibility_checker=result.redirect_to_eligibility_checker,
        eligibility_checker_paths=list(result.eligibility_checker_paths),
        verified_facts_used=list(result.verified_facts_used),
        unverified_warnings=list(result.unverified_warnings),
        sources=[_to_source_response(src) for src in result.sources],
        disclaimer=result.disclaimer,
        fallback_notice=result.fallback_notice,
    )


def explain_scheme(
    session: Session,
    slug: str,
    payload: SchemeExplainRequest,
    *,
    app_settings: Settings = settings,
    provider: AIProvider | None = None,
) -> SchemeExplanationResponse | None:
    """Return a plain-language DB-grounded scheme explanation, or None if slug does not exist."""
    result = run_scheme_explanation(
        session,
        slug,
        focus=payload.focus,
        language=payload.language,
        app_settings=app_settings,
        provider=provider,
    )
    if result is None:
        return None

    return SchemeExplanationResponse(
        scheme_slug=result.scheme_slug,
        scheme_name=result.scheme_name,
        verification_status=VerificationStatus(result.verification_status),
        language=result.language,
        mode=result.mode,
        simple_summary=result.simple_summary,
        key_benefits=list(result.key_benefits),
        verified_requirements=list(result.verified_requirements),
        unverified_items=list(result.unverified_items),
        required_documents=[
            ExplainedDocumentResponse(
                document_key=doc.document_key,
                name=LocalizedTextResponse(en=doc.name_en, te=doc.name_te),
                description=(
                    LocalizedTextResponse(en=doc.description_en, te=doc.description_te)
                    if doc.description_en is not None
                    else None
                ),
                is_mandatory=doc.is_mandatory,
                review_status=ReviewStatus(doc.review_status),
                source_key=doc.source_key,
            )
            for doc in result.required_documents
        ],
        sources=[_to_source_response(src) for src in result.sources],
        eligibility_checker_path=result.eligibility_checker_path,
        disclaimer=result.disclaimer,
        fallback_notice=result.fallback_notice,
    )
