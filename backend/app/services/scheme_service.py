from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.eligibility import get_required_fields, load_scheme_from_orm
from app.models import (
    EligibilityRule,
    GovernmentLevel,
    RequiredDocument,
    ReviewStatus,
    Scheme,
    SchemeCategory,
    SchemeSource,
    VerificationStatus,
)
from app.schemas.api import (
    CategoryListResponse,
    CategoryResponse,
    CategorySummaryResponse,
    EligibilityRuleResponse,
    LocalizedTextResponse,
    RequiredDocumentResponse,
    SchemeDetailResponse,
    SchemeListResponse,
    SchemeSummaryResponse,
    SourceResponse,
)


def _to_source_response(src: SchemeSource) -> SourceResponse:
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


def _matches_search(scheme: Scheme, query: str) -> bool:
    needle = query.strip().lower()
    if not needle:
        return True
    haystacks = [
        scheme.slug,
        str(scheme.name.get("en", "")),
        str(scheme.name.get("te") or ""),
        str(scheme.short_description.get("en", "")),
        str(scheme.short_description.get("te") or ""),
    ]
    return any(needle in text.lower() for text in haystacks)


def list_categories(session: Session) -> CategoryListResponse:
    """Return all scheme categories ordered by slug with scheme counts."""
    stmt = (
        select(SchemeCategory, func.count(Scheme.id).label("scheme_count"))
        .outerjoin(Scheme, Scheme.category_id == SchemeCategory.id)
        .group_by(SchemeCategory.id)
        .order_by(SchemeCategory.slug.asc())
    )
    rows = session.execute(stmt).all()
    items = [
        CategoryResponse(
            slug=cat.slug,
            name=LocalizedTextResponse.model_validate(cat.name),
            description=LocalizedTextResponse.model_validate(cat.description) if cat.description else None,
            scheme_count=int(count),
        )
        for cat, count in rows
    ]
    return CategoryListResponse(items=items, total=len(items))


def list_schemes(
    session: Session,
    *,
    category: str | None = None,
    government_level: GovernmentLevel | None = None,
    state_code: str | None = None,
    verification_status: VerificationStatus | None = None,
    active_only: bool = True,
    search: str | None = None,
    limit: int = 20,
    offset: int = 0,
) -> SchemeListResponse:
    """List schemes with safe parameterized filters, eager loading, and pagination."""
    stmt = (
        select(Scheme)
        .options(
            selectinload(Scheme.category),
            selectinload(Scheme.sources),
            selectinload(Scheme.eligibility_rules),
        )
        .order_by(Scheme.slug.asc())
    )

    if active_only:
        stmt = stmt.where(Scheme.is_active.is_(True))
    if category is not None and category.strip():
        stmt = stmt.join(Scheme.category).where(SchemeCategory.slug == category.strip().lower())
    if government_level is not None:
        stmt = stmt.where(Scheme.government_level == government_level)
    if state_code is not None and state_code.strip():
        stmt = stmt.where(func.upper(Scheme.state_code) == state_code.strip().upper())
    if verification_status is not None:
        stmt = stmt.where(Scheme.verification_status == verification_status)

    schemes = list(session.scalars(stmt).all())
    if search is not None and search.strip():
        schemes = [s for s in schemes if _matches_search(s, search)]

    total = len(schemes)
    page = schemes[offset : offset + limit]

    items: list[SchemeSummaryResponse] = []
    for scheme in page:
        verified_count = sum(
            1 for rule in scheme.eligibility_rules if rule.review_status == ReviewStatus.VERIFIED
        )
        unverified_count = len(scheme.eligibility_rules) - verified_count
        items.append(
            SchemeSummaryResponse(
                slug=scheme.slug,
                name=LocalizedTextResponse.model_validate(scheme.name),
                short_description=LocalizedTextResponse.model_validate(scheme.short_description),
                category=CategorySummaryResponse(
                    slug=scheme.category.slug,
                    name=LocalizedTextResponse.model_validate(scheme.category.name),
                ),
                government_level=scheme.government_level,
                state_code=scheme.state_code,
                official_url=scheme.official_url,
                verification_status=scheme.verification_status,
                last_verified_at=scheme.last_verified_at,
                is_active=scheme.is_active,
                sources_count=len(scheme.sources),
                verified_rules_count=verified_count,
                unverified_rules_count=unverified_count,
            )
        )

    return SchemeListResponse(items=items, total=total, limit=limit, offset=offset)


def get_official_application_process(scheme: Scheme) -> LocalizedTextResponse | None:
    """Return stored application process or a strictly source-backed portal instruction."""
    if scheme.application_process:
        return LocalizedTextResponse.model_validate(scheme.application_process)
    portal = scheme.application_url or scheme.official_url
    dept_en = str(scheme.department.get("en", "the administering government authority")).strip()
    dept_te = str(scheme.department.get("te") or dept_en).strip()
    if portal:
        return LocalizedTextResponse(
            en=(
                f"Review official guidelines and submit/verify your application through {portal} "
                f"or an authorized service desk designated by {dept_en}, carrying the listed required documents."
            ),
            te=(
                f"జాబితా చేసిన అవసరమైన పత్రాలతో {portal} అధికారిక పోర్టల్ లేదా {dept_te} "
                "నిర్దేశించిన అధీకృత సేవా కేంద్రం ద్వారా దరఖాస్తు/ధృవీకరణ పూర్తి చేయండి."
            ),
            hi=(
                f"सूचीबद्ध आवश्यक दस्तावेजों के साथ आधिकारिक पोर्टल {portal} या {dept_en} "
                "द्वारा नामित अधिकृत सेवा केंद्र के माध्यम से आवेदन/सत्यापन पूरा करें।"
            ),
        )
    return LocalizedTextResponse(
        en=f"Consult {dept_en} and the cited official source notices for current application procedures.",
        te=f"ప్రస్తుత దరఖాస్తు విధానాల కోసం {dept_te} మరియు అధికారిక ప్రభుత్వ ప్రకటనలను చూడండి.",
        hi=f"वर्तमान आवेदन प्रक्रिया के लिए {dept_en} और आधिकारिक सरकारी सूचनाओं को देखें।",
    )


def get_scheme_detail(session: Session, slug: str) -> SchemeDetailResponse | None:
    """Fetch complete scheme details, sources, rules, and required documents by slug."""
    stmt = (
        select(Scheme)
        .where(Scheme.slug == slug)
        .options(
            selectinload(Scheme.category),
            selectinload(Scheme.sources),
            selectinload(Scheme.eligibility_rules).selectinload(EligibilityRule.source),
            selectinload(Scheme.required_documents).selectinload(RequiredDocument.source),
        )
    )
    scheme = session.scalar(stmt)
    if scheme is None:
        return None

    loaded = load_scheme_from_orm(scheme)
    required_fields = get_required_fields(loaded, verified_only=True)

    sorted_sources = sorted(scheme.sources, key=lambda s: s.source_key)
    sorted_rules = sorted(scheme.eligibility_rules, key=lambda r: r.rule_key)
    sorted_docs = sorted(scheme.required_documents, key=lambda d: d.document_key)

    return SchemeDetailResponse(
        slug=scheme.slug,
        name=LocalizedTextResponse.model_validate(scheme.name),
        short_description=LocalizedTextResponse.model_validate(scheme.short_description),
        benefit_summary=(
            LocalizedTextResponse.model_validate(scheme.benefit_summary)
            if scheme.benefit_summary
            else None
        ),
        application_process=get_official_application_process(scheme),
        application_url=scheme.application_url or scheme.official_url,
        department=LocalizedTextResponse.model_validate(scheme.department),
        category=CategorySummaryResponse(
            slug=scheme.category.slug,
            name=LocalizedTextResponse.model_validate(scheme.category.name),
        ),
        government_level=scheme.government_level,
        state_code=scheme.state_code,
        official_url=scheme.official_url,
        verification_status=scheme.verification_status,
        last_verified_at=scheme.last_verified_at,
        is_active=scheme.is_active,
        required_fields=required_fields,
        sources=[_to_source_response(src) for src in sorted_sources],
        eligibility_rules=[
            EligibilityRuleResponse(
                rule_key=rule.rule_key,
                field_name=rule.field_name,
                operator=rule.operator.value if hasattr(rule.operator, "value") else str(rule.operator),
                rule_value=rule.rule_value,
                description=LocalizedTextResponse.model_validate(rule.description),
                is_mandatory=rule.is_mandatory,
                is_exclusion=rule.is_exclusion,
                review_status=rule.review_status,
                source_excerpt=rule.source_excerpt,
                source_key=rule.source.source_key,
            )
            for rule in sorted_rules
        ],
        required_documents=[
            RequiredDocumentResponse(
                document_key=doc.document_key,
                name=LocalizedTextResponse.model_validate(doc.name),
                description=(
                    LocalizedTextResponse.model_validate(doc.description)
                    if doc.description
                    else None
                ),
                is_mandatory=doc.is_mandatory,
                review_status=doc.review_status,
                source_key=doc.source.source_key,
            )
            for doc in sorted_docs
        ],
    )
