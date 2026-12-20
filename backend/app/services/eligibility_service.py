from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, selectinload

from app.eligibility import (
    ApplicantData,
    DataConflict,
    EligibilityEngine,
    EligibilityOutcome,
    SourceReference,
)
from app.eligibility.explanations import sanitize_for_explanation
from app.models import EligibilityEvent, EligibilityRule, RequiredDocument, Scheme
from app.schemas.api import (
    AlternativeSchemeResponse,
    ConflictResponse,
    EligibilityAssessmentResponse,
    EligibilityCheckRequest,
    LocalizedTextResponse,
    RequiredDocumentResponse,
    RuleEvaluationResponse,
    SourceResponse,
)
from app.services.scheme_service import get_official_application_process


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


_ALT_OUTCOME_RANK = {
    EligibilityOutcome.ELIGIBLE: 4,
    EligibilityOutcome.POTENTIALLY_ELIGIBLE: 3,
    EligibilityOutcome.INSUFFICIENT_INFORMATION: 2,
}


def _find_alternative_schemes(
    session: Session,
    *,
    excluded_slug: str,
    target_category_slug: str | None,
    applicant: ApplicantData,
    limit: int = 4,
) -> list[AlternativeSchemeResponse]:
    """Suggest deterministic alternative schemes when the target scheme returns NOT_ELIGIBLE."""
    stmt = (
        select(Scheme)
        .where(Scheme.is_active.is_(True), Scheme.slug != excluded_slug)
        .order_by(Scheme.slug.asc())
        .options(
            selectinload(Scheme.category),
            selectinload(Scheme.sources),
            selectinload(Scheme.eligibility_rules).selectinload(EligibilityRule.source),
        )
    )
    candidates = list(session.scalars(stmt).all())
    engine = EligibilityEngine()
    applicant_state = str(
        applicant.fields.get("domicile_state") or applicant.fields.get("state_code") or ""
    ).strip().upper()

    ranked: list[tuple[int, str, AlternativeSchemeResponse]] = []
    for scheme in candidates:
        gov_level = scheme.government_level.value if hasattr(scheme.government_level, "value") else str(scheme.government_level)
        if applicant_state and gov_level == "STATE" and scheme.state_code and scheme.state_code.upper() != applicant_state:
            continue
        alt_res = engine.evaluate(scheme, applicant)
        rank = _ALT_OUTCOME_RANK.get(alt_res.outcome, 0)
        if rank == 0:
            continue
        cat_slug = scheme.category.slug if scheme.category else ""
        same_category = bool(target_category_slug and cat_slug == target_category_slug)
        score = rank * 100 + (30 if same_category else 0) + (10 if gov_level == "CENTRAL" else 5)
        if alt_res.outcome == EligibilityOutcome.ELIGIBLE:
            reason = "All evaluated verified rules passed for your supplied profile."
        elif alt_res.outcome == EligibilityOutcome.POTENTIALLY_ELIGIBLE:
            reason = "Compatible with supplied details; pending unverified/NEEDS_REVIEW confirmation."
        else:
            reason = (
                f"Worth checking — {len(alt_res.missing_fields)} field(s) needed to complete eligibility check."
            )
        if same_category:
            reason = f"Same category alternative. {reason}"

        ranked.append(
            (
                score,
                scheme.slug,
                AlternativeSchemeResponse(
                    slug=scheme.slug,
                    name=LocalizedTextResponse.model_validate(scheme.name),
                    category_slug=cat_slug,
                    government_level=scheme.government_level,
                    state_code=scheme.state_code,
                    verification_status=scheme.verification_status,
                    outcome=alt_res.outcome,
                    benefit_summary=(
                        LocalizedTextResponse.model_validate(scheme.benefit_summary)
                        if scheme.benefit_summary
                        else None
                    ),
                    official_url=scheme.official_url,
                    reason=reason,
                    checker_path=f"/schemes/{scheme.slug}",
                ),
            )
        )

    ranked.sort(key=lambda item: (-item[0], item[1]))
    return [item[2] for item in ranked[:limit]]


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
    try:
        session.add(
            EligibilityEvent(
                scheme_slug=result.scheme_slug,
                outcome=result.outcome.value,
                is_definitive=result.is_definitive,
                missing_fields_count=len(result.missing_fields),
                conflicts_count=len(result.conflicts),
                language=payload.language,
            )
        )
        session.commit()
    except SQLAlchemyError:
        session.rollback()
    scheme_meta = session.scalar(
        select(Scheme)
        .where(Scheme.slug == slug)
        .options(
            selectinload(Scheme.category),
            selectinload(Scheme.required_documents).selectinload(RequiredDocument.source),
        )
    )
    benefit_summary = (
        LocalizedTextResponse.model_validate(scheme_meta.benefit_summary)
        if scheme_meta is not None and scheme_meta.benefit_summary
        else None
    )
    application_process = get_official_application_process(scheme_meta) if scheme_meta is not None else None
    application_url = (
        (scheme_meta.application_url or scheme_meta.official_url) if scheme_meta is not None else None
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
    alternative_schemes = (
        _find_alternative_schemes(
            session,
            excluded_slug=slug,
            target_category_slug=scheme_meta.category.slug if scheme_meta and scheme_meta.category else None,
            applicant=applicant,
        )
        if result.outcome == EligibilityOutcome.NOT_ELIGIBLE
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
        application_url=application_url,
        benefit_summary=benefit_summary,
        application_process=application_process,
        required_documents=required_documents,
        alternative_schemes=alternative_schemes,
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
