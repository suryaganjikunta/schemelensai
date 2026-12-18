from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.eligibility import ApplicantData, DataConflict, EligibilityEngine, SourceReference
from app.eligibility.explanations import sanitize_for_explanation
from app.models import RequiredDocument, Scheme
from app.schemas.api import (
    ConflictResponse,
    EligibilityAssessmentResponse,
    EligibilityCheckRequest,
    LocalizedTextResponse,
    RequiredDocumentResponse,
    RuleEvaluationResponse,
    SourceResponse,
)


def _to_source_response(src: SourceReference) -> SourceResponse:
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


def _redact_conflict_values(conflict: DataConflict) -> dict[str, str]:
    fallback_field = conflict.fields[0] if conflict.fields else ""
    redacted: dict[str, str] = {}
    for key, value in conflict.values.items():
        field_ctx = key if key in conflict.fields else (fallback_field or key)
        redacted[key] = sanitize_for_explanation(field_ctx, value)
    return redacted


def assess_scheme_eligibility(
    session: Session,
    slug: str,
    payload: EligibilityCheckRequest,
) -> EligibilityAssessmentResponse:
    """Evaluate applicant eligibility deterministically and return a sanitized API response."""
    applicant = ApplicantData(
        fields=payload.fields,
        document_fields=payload.document_fields,
        exemptions=payload.exemptions,
        verified_exemptions=payload.verified_exemptions,
        language=payload.language,
    )
    result = EligibilityEngine().evaluate_from_session(session, slug, applicant)
    scheme_meta = session.scalar(
        select(Scheme)
        .where(Scheme.slug == slug)
        .options(selectinload(Scheme.required_documents).selectinload(RequiredDocument.source))
    )
    benefit_summary = (
        LocalizedTextResponse.model_validate(scheme_meta.benefit_summary)
        if scheme_meta is not None and scheme_meta.benefit_summary
        else None
    )
    required_documents = (
        [
            RequiredDocumentResponse(
                document_key=doc.document_key,
                name=LocalizedTextResponse.model_validate(doc.name),
                description=LocalizedTextResponse.model_validate(doc.description) if doc.description else None,
                is_mandatory=doc.is_mandatory,
                review_status=doc.review_status,
                source_key=doc.source.source_key,
            )
            for doc in sorted(scheme_meta.required_documents, key=lambda d: d.document_key)
        ]
        if scheme_meta is not None
        else []
    )

    return EligibilityAssessmentResponse(
        scheme_slug=result.scheme_slug,
        scheme_name=result.scheme_name,
        government_level=result.government_level,
        state_code=result.state_code,
        scheme_verification_status=result.scheme_verification_status,
        last_verified_at=result.last_verified_at,
        official_url=result.official_url,
        benefit_summary=benefit_summary,
        required_documents=required_documents,
        outcome=result.outcome,
        is_definitive=result.is_definitive,
        summary=result.summary,
        disclaimer=result.disclaimer,
        required_fields=result.required_fields,
        missing_fields=result.missing_fields,
        conflicts=[
            ConflictResponse(
                fields=conflict.fields,
                reason=conflict.reason,
                values=_redact_conflict_values(conflict),
            )
            for conflict in result.conflicts
        ],
        rule_results=[
            RuleEvaluationResponse(
                rule_key=rr.rule_key,
                field_name=rr.field_name,
                operator=rr.operator,
                is_mandatory=rr.is_mandatory,
                is_exclusion=rr.is_exclusion,
                review_status=rr.review_status,
                status=rr.status,
                explanation=rr.explanation,
                source_excerpt=rr.source_excerpt,
                source=_to_source_response(rr.source),
            )
            for rr in result.rule_results
        ],
        verified_rules_count=result.verified_rules_count,
        unverified_rules_count=result.unverified_rules_count,
        sources=[_to_source_response(src) for src in result.sources],
    )
