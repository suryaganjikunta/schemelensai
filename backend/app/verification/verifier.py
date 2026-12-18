"""Offline, explainable verification engine for forwarded government scheme messages (R1).

Designed as a stateless service function (`verify_forwarded_message`) so FastAPI routes,
future screenshot OCR pipelines, and Telegram/WhatsApp bots can call the exact same verifier.
"""

from __future__ import annotations

import re

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.ai.context_builder import (
    _score_scheme_match,
    _tokenize,
    build_scheme_context_from_orm,
    pick_localized_field,
)
from app.ai.types import GroundedSchemeContext, GroundedSource, Language
from app.models import EligibilityRule, RequiredDocument, Scheme
from app.verification.claim_analyzer import analyze_claims
from app.verification.classifier import ClassifierPrediction, get_classifier_for_contexts
from app.verification.enums import (
    ClaimCheckStatus,
    IndicatorSeverity,
    MessageChannel,
    UrlTrustStatus,
    VerificationVerdict,
)
from app.verification.phrase_analyzer import analyze_phrases
from app.verification.types import (
    ClassifierAssessment,
    MatchedSchemeSummary,
    MessageVerificationResult,
    VerificationIndicator,
)
from app.verification.url_analyzer import analyze_urls, extract_urls, find_schemes_from_urls

MIN_MESSAGE_LENGTH = 10
MAX_MESSAGE_LENGTH = 4000


class SchemeNotFoundError(LookupError):
    """Raised when an explicitly requested scheme_slug is not in the database."""

_CONTROL_CHARS_KEEP_NL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

_VERIFICATION_DISCLAIMER_EN = (
    "Explainable rule- and database-backed verification only; this verdict does not guarantee "
    "government sanction or replace official portal announcements. Check cited .gov.in portals directly."
)
_VERIFICATION_DISCLAIMER_TE = (
    "ఇది నిబంధనలు మరియు డేటాబేస్ ఆధారిత వివరణ మాత్రమే; ఇది ప్రభుత్వ ఆమోదానికి హామీ ఇవ్వదు. "
    "ఎల్లప్పుడూ దిగువ ఇచ్చిన అధికారిక .gov.in పోర్టల్‌లో తనిఖీ చేయండి."
)


def sanitize_forwarded_message(message: str) -> str:
    """Normalize forwarded text safely while enforcing length bounds."""
    if not isinstance(message, str):
        raise ValueError("Message must be a string.")
    cleaned = _CONTROL_CHARS_KEEP_NL_RE.sub(" ", message).replace("\r\n", "\n").replace("\r", "\n")
    lines = [" ".join(line.split()) for line in cleaned.split("\n")]
    normalized = "\n".join(line for line in lines if line).strip()
    if len(normalized) < MIN_MESSAGE_LENGTH:
        raise ValueError(f"Message must be at least {MIN_MESSAGE_LENGTH} characters.")
    if len(normalized) > MAX_MESSAGE_LENGTH:
        raise ValueError(f"Message must not exceed {MAX_MESSAGE_LENGTH} characters.")
    return normalized


def _load_active_scheme_contexts(session: Session) -> list[GroundedSchemeContext]:
    stmt = (
        select(Scheme)
        .where(Scheme.is_active.is_(True))
        .order_by(Scheme.slug.asc())
        .options(
            selectinload(Scheme.category),
            selectinload(Scheme.sources),
            selectinload(Scheme.eligibility_rules).selectinload(EligibilityRule.source),
            selectinload(Scheme.required_documents).selectinload(RequiredDocument.source),
        )
    )
    return [build_scheme_context_from_orm(s) for s in session.scalars(stmt).all()]


def _resolve_matched_schemes(
    message_text: str,
    raw_urls: list[str],
    all_contexts: list[GroundedSchemeContext],
    *,
    scheme_slug: str | None = None,
) -> tuple[GroundedSchemeContext, ...]:
    if scheme_slug is not None and scheme_slug.strip():
        target = scheme_slug.strip()
        for ctx in all_contexts:
            if ctx.slug == target:
                return (ctx,)
        raise SchemeNotFoundError(f"Scheme '{target}' not found")

    by_slug: dict[str, GroundedSchemeContext] = {}
    for ctx in find_schemes_from_urls(raw_urls, all_contexts):
        by_slug[ctx.slug] = ctx

    lowered = message_text.lower()
    query_tokens = _tokenize(lowered)
    if query_tokens:
        scored = [
            (score, ctx)
            for ctx in all_contexts
            if (score := _score_scheme_match(ctx, lowered, query_tokens)) > 0
        ]
        if scored:
            scored.sort(key=lambda pair: (-pair[0], pair[1].slug))
            top_score = scored[0][0]
            for score, ctx in scored:
                if score >= max(2, top_score // 2):
                    by_slug[ctx.slug] = ctx

    return tuple(sorted(by_slug.values(), key=lambda c: c.slug))


def _collect_official_sources(
    matched_schemes: tuple[GroundedSchemeContext, ...],
) -> tuple[GroundedSource, ...]:
    seen: dict[str, GroundedSource] = {}
    for ctx in matched_schemes:
        for src in ctx.sources:
            seen.setdefault(src.source_key, src)
    return tuple(sorted(seen.values(), key=lambda s: s.source_key))


def _build_indicators(
    *,
    matched_schemes: tuple[GroundedSchemeContext, ...],
    url_findings,
    phrase_findings,
    claim_findings,
) -> tuple[VerificationIndicator, ...]:
    items: list[VerificationIndicator] = []

    if matched_schemes:
        names = ", ".join(f"{c.name_en} [{c.verification_status}]" for c in matched_schemes)
        items.append(
            VerificationIndicator(
                code="scheme_matched",
                severity=IndicatorSeverity.POSITIVE,
                title="Matched Registered Scheme(s)",
                detail=f"Referenced scheme(s) found in database: {names}.",
            )
        )
    else:
        items.append(
            VerificationIndicator(
                code="no_registered_scheme_match",
                severity=IndicatorSeverity.WARNING,
                title="No Matching Scheme in Verified Registry",
                detail="The forwarded text does not clearly match a scheme stored in the SchemeProof AI database.",
            )
        )

    for ctx in matched_schemes:
        if ctx.verification_status != "VERIFIED" or ctx.unverified_rules:
            items.append(
                VerificationIndicator(
                    code="scheme_partially_verified",
                    severity=IndicatorSeverity.WARNING,
                    title=f"{ctx.name_en} Includes Pending Rules",
                    detail=(
                        f"Status is {ctx.verification_status}: {len(ctx.unverified_rules)} rule(s) "
                        f"remain NEEDS_REVIEW pending direct Government Order verification."
                    ),
                )
            )

    for url_item in url_findings:
        if url_item.status == UrlTrustStatus.OFFICIAL_MATCHED:
            sev = IndicatorSeverity.POSITIVE
            title = f"Official Portal Verified ({url_item.host})"
        elif url_item.status == UrlTrustStatus.OFFICIAL_GOV_DOMAIN:
            sev = IndicatorSeverity.POSITIVE
            title = f"Official Government Domain ({url_item.host})"
        elif url_item.status in (UrlTrustStatus.URL_SHORTENER, UrlTrustStatus.UNVERIFIED_EXTERNAL):
            sev = IndicatorSeverity.WARNING
            title = f"Unverified or Shortened Link ({url_item.host or url_item.url})"
        else:
            sev = IndicatorSeverity.CRITICAL
            title = f"Suspicious Link Detected ({url_item.host or url_item.url})"

        items.append(
            VerificationIndicator(
                code=f"url_{url_item.status.value.lower()}",
                severity=sev,
                title=title,
                detail=url_item.reason,
            )
        )

    for phrase in phrase_findings:
        items.append(
            VerificationIndicator(
                code=phrase.code,
                severity=phrase.severity,
                title=f"{phrase.category}: '{phrase.matched_phrase}'",
                detail=phrase.reason,
            )
        )

    for claim in claim_findings:
        if claim.status == ClaimCheckStatus.SUPPORTED:
            sev = IndicatorSeverity.POSITIVE
            title = f"Claim Matches Verified Record ({claim.claimed_text})"
        elif claim.status == ClaimCheckStatus.CONTRADICTED:
            sev = IndicatorSeverity.WARNING
            title = f"Claim Contradicts Verified Record ({claim.claimed_text})"
        else:
            sev = IndicatorSeverity.WARNING
            title = f"Claim Needs Official Confirmation ({claim.claimed_text})"

        items.append(
            VerificationIndicator(
                code=f"claim_{claim.claim_type}_{claim.status.value.lower()}",
                severity=sev,
                title=title,
                detail=claim.reason,
            )
        )

    return tuple(items)


def _decide_verdict(
    *,
    matched_schemes: tuple[GroundedSchemeContext, ...],
    url_findings,
    phrase_findings,
    claim_findings,
) -> VerificationVerdict:
    has_critical_phrase = any(p.severity == IndicatorSeverity.CRITICAL for p in phrase_findings)
    has_suspicious_domain = any(u.status == UrlTrustStatus.SUSPICIOUS_DOMAIN for u in url_findings)
    has_shortener = any(u.status == UrlTrustStatus.URL_SHORTENER for u in url_findings)
    has_warning_phrase = any(p.severity == IndicatorSeverity.WARNING for p in phrase_findings)
    has_contradiction = any(c.status == ClaimCheckStatus.CONTRADICTED for c in claim_findings)
    has_unverified_external = any(u.status == UrlTrustStatus.UNVERIFIED_EXTERNAL for u in url_findings)

    # 1. Clear fraud / phishing signals take highest priority even if official links appear too.
    if has_suspicious_domain or has_critical_phrase:
        return VerificationVerdict.LIKELY_FAKE
    if has_shortener and (has_warning_phrase or has_contradiction):
        return VerificationVerdict.LIKELY_FAKE

    # 2. Misleading claims, contradicted DB facts, urgency pressure, or unofficial/short links.
    if (
        has_contradiction
        or has_shortener
        or (has_unverified_external and bool(matched_schemes))
        or has_warning_phrase
    ):
        return VerificationVerdict.MISLEADING

    # 3. Genuine ONLY when positive DB-backed evidence exists with zero suspicious signals.
    has_any_suspicious_url = any(u.is_suspicious for u in url_findings)
    has_official_matched = any(u.status == UrlTrustStatus.OFFICIAL_MATCHED for u in url_findings)
    has_supported_claim = any(c.status == ClaimCheckStatus.SUPPORTED for c in claim_findings)
    has_verified_scheme = any(c.verification_status == "VERIFIED" for c in matched_schemes)

    if (
        not has_any_suspicious_url
        and not phrase_findings
        and matched_schemes
        and (has_official_matched or (has_verified_scheme and has_supported_claim))
    ):
        return VerificationVerdict.LIKELY_GENUINE

    # 4. Insufficient evidence never defaults to genuine.
    return VerificationVerdict.UNKNOWN_NEEDS_REVIEW


def _build_summary_and_actions(
    verdict: VerificationVerdict,
    *,
    language: Language,
    matched_schemes: tuple[GroundedSchemeContext, ...],
    official_sources: tuple[GroundedSource, ...],
) -> tuple[str, tuple[str, ...]]:
    scheme_names = ", ".join(
        pick_localized_field(c.name_en, c.name_te, language)[0] for c in matched_schemes
    )
    primary_url = (
        (matched_schemes[0].official_url if matched_schemes else None)
        or (official_sources[0].url if official_sources else None)
    )

    if language == "te":
        if verdict == VerificationVerdict.LIKELY_GENUINE:
            summary = (
                f"ఈ సందేశం ధృవీకరించబడిన అధికారిక సమాచారంతో ({scheme_names}) సరిపోలుతోంది మరియు మోసపూరిత సూచనలు కనిపించలేదు. "
                "అయినప్పటికీ, దరఖాస్తుకు ముందు అధికారిక పోర్టల్‌లో వివరాలను నిర్ధారించుకోండి."
            )
        elif verdict == VerificationVerdict.LIKELY_FAKE:
            summary = (
                "హెచ్చరిక: ఈ సందేశంలో అనుమానాస్పద లింక్‌లు, ఫీజు/UPI డిమాండ్లు, OTP/పిన్ అభ్యర్థనలు లేదా మోసపూరిత ఫార్వర్డ్ సూచనలు కనిపించాయి. "
                "ఈ లింక్‌లపై క్లిక్ చేయవద్దు లేదా వ్యక్తిగత/బ్యాంక్ వివరాలు పంచుకోవద్దు."
            )
        elif verdict == VerificationVerdict.MISLEADING:
            summary = (
                "ఈ సందేశంలో డేటాబేస్‌లోని అధికారిక పథక వివరాలతో విభేదించే అంశాలు, అనధికారిక/షార్ట్ లింక్ లేదా అత్యవసర ఒత్తిడి పదజాలం ఉన్నాయి."
            )
        else:
            summary = (
                "ఈ సందేశాన్ని ధృవీకరించడానికి సరిపడా అధికారిక ఆధారాలు లేదా సరిపోలే పథక రికార్డు లేదు. "
                "దయచేసి అధికారిక .gov.in పోర్టల్ ద్వారా నేరుగా నిర్ధారించుకోండి."
            )
        actions = [
            "అధికారిక .gov.in పోర్టల్ ద్వారా మాత్రమే పథక వివరాలు మరియు దరఖాస్తులను తనిఖీ చేయండి.",
            "ఫీజులు, UPI చెల్లింపులు, OTP, ATM పిన్ లేదా తెలియని APK ఫైల్‌లను ఎప్పుడూ షేర్ చేయవద్దు.",
        ]
        if primary_url:
            actions.insert(0, f"అధికారిక వెబ్‌సైట్‌ను సందర్శించండి: {primary_url}")
        return summary, tuple(actions)

    if verdict == VerificationVerdict.LIKELY_GENUINE:
        summary = (
            f"Message aligns with verified registry records for {scheme_names} and shows no scam or "
            "phishing indicators. Always confirm live deadlines directly on the official portal."
        )
    elif verdict == VerificationVerdict.LIKELY_FAKE:
        summary = (
            "Warning: Strong scam/phishing indicators were detected (such as a spoofed domain, APK download, "
            "fee/UPI demand, OTP request, or chain-forward bait). Do not click unverified links or share credentials."
        )
    elif verdict == VerificationVerdict.MISLEADING:
        summary = (
            "Caution: The message contains claims that contradict verified database records, uses urgency pressure, "
            "or includes an unverified/shortened URL instead of an official .gov.in portal."
        )
    else:
        summary = (
            "Insufficient verified evidence to confirm whether this forwarded message is genuine or fake. "
            "No clear scam markers were triggered, but supporting official links or verified claims are absent."
        )

    actions_en: list[str] = []
    if primary_url:
        actions_en.append(f"Verify details directly on the official portal: {primary_url}")
    if matched_schemes:
        actions_en.append(
            f"Use SchemeProof AI's deterministic Eligibility Checker at /schemes/{matched_schemes[0].slug} before applying."
        )
    actions_en.extend(
        [
            "Never pay registration fees or share OTPs, Aadhaar/bank details via forwarded links or unknown numbers.",
            "Report suspected cyber fraud on cybercrime.gov.in or helpline 1930.",
        ]
    )
    return summary, tuple(actions_en)


def _collect_highlighted_terms(
    verdict: VerificationVerdict,
    phrase_findings,
    prediction: ClassifierPrediction,
    *,
    limit: int = 10,
) -> tuple[str, ...]:
    if verdict not in (VerificationVerdict.LIKELY_FAKE, VerificationVerdict.MISLEADING):
        return ()

    terms: list[str] = []
    seen: set[str] = set()

    for finding in phrase_findings:
        candidate = finding.matched_phrase.strip()
        key = candidate.casefold()
        if candidate and key not in seen:
            seen.add(key)
            terms.append(candidate)
            if len(terms) >= limit:
                return tuple(terms)

    for risk_term in prediction.top_risk_terms:
        candidate = risk_term.strip()
        key = candidate.casefold()
        if candidate and key not in seen:
            seen.add(key)
            terms.append(candidate)
            if len(terms) >= limit:
                return tuple(terms)

    return tuple(terms)


def verify_forwarded_message(
    session: Session,
    message_text: str,
    *,
    channel: MessageChannel = MessageChannel.WHATSAPP,
    language: Language = "en",
    scheme_slug: str | None = None,
) -> MessageVerificationResult:
    """Deterministically verify a pasted forwarded message (or OCR/bot text) offline against DB records."""
    cleaned = sanitize_forwarded_message(message_text)
    all_contexts = _load_active_scheme_contexts(session)
    raw_urls = extract_urls(cleaned)
    matched_schemes = _resolve_matched_schemes(
        cleaned,
        raw_urls,
        all_contexts,
        scheme_slug=scheme_slug,
    )

    url_findings = analyze_urls(raw_urls, matched_schemes, all_contexts)
    phrase_findings = analyze_phrases(cleaned)
    claim_findings = analyze_claims(cleaned, matched_schemes)
    indicators = _build_indicators(
        matched_schemes=matched_schemes,
        url_findings=url_findings,
        phrase_findings=phrase_findings,
        claim_findings=claim_findings,
    )
    verdict = _decide_verdict(
        matched_schemes=matched_schemes,
        url_findings=url_findings,
        phrase_findings=phrase_findings,
        claim_findings=claim_findings,
    )

    clf = get_classifier_for_contexts(all_contexts)
    prediction = clf.predict(
        cleaned,
        matched_contexts=matched_schemes,
        all_contexts=all_contexts,
        url_findings=url_findings,
        phrase_findings=phrase_findings,
        claim_findings=claim_findings,
    )

    # Classifier never overrides LIKELY_GENUINE or grants genuineness without DB proof;
    # it may flag uncategorized high-confidence scam patterns when R1 returns UNKNOWN_NEEDS_REVIEW.
    if (
        verdict == VerificationVerdict.UNKNOWN_NEEDS_REVIEW
        and prediction.predicted_label == "LIKELY_FAKE"
        and prediction.confidence >= 0.90
        and len(prediction.top_risk_terms) >= 2
    ):
        verdict = VerificationVerdict.LIKELY_FAKE
        indicators = (
            *indicators,
            VerificationIndicator(
                code="classifier_scam_pattern",
                severity=IndicatorSeverity.CRITICAL,
                title="High-Risk Scam Pattern Detected",
                detail=(
                    "Offline Naive Bayes risk model flagged strong scam/phishing phrasing "
                    f"({', '.join(prediction.top_risk_terms[:3])})."
                ),
            ),
        )

    highlighted_terms = _collect_highlighted_terms(verdict, phrase_findings, prediction)
    classifier_assessment = ClassifierAssessment(
        predicted_label=prediction.predicted_label,
        confidence=prediction.confidence,
        probabilities=dict(prediction.probabilities),
        top_risk_terms=prediction.top_risk_terms,
        train_sample_count=clf.train_size,
    )

    official_sources = _collect_official_sources(matched_schemes)
    summary, actions = _build_summary_and_actions(
        verdict,
        language=language,
        matched_schemes=matched_schemes,
        official_sources=official_sources,
    )

    suspicious_urls = tuple(u for u in url_findings if u.is_suspicious)
    basis_note = (
        "Determined offline using explainable domain checks, EN/TE fraud-phrase rules, "
        "SQLAlchemy verified scheme comparison, and an 80%-split-trained Naive Bayes risk classifier "
        "(no external AI verdict or unverified dataset claims)."
    )

    return MessageVerificationResult(
        verdict=verdict,
        basis_note=basis_note,
        summary=summary,
        channel=channel,
        language=language,
        matched_schemes=tuple(
            MatchedSchemeSummary(
                slug=c.slug,
                name_en=c.name_en,
                name_te=c.name_te,
                verification_status=c.verification_status,
                official_url=c.official_url,
            )
            for c in matched_schemes
        ),
        indicators=indicators,
        suspicious_phrases=phrase_findings,
        urls=url_findings,
        suspicious_urls=suspicious_urls,
        claim_checks=claim_findings,
        official_sources=official_sources,
        recommended_actions=actions,
        disclaimer=_VERIFICATION_DISCLAIMER_TE if language == "te" else _VERIFICATION_DISCLAIMER_EN,
        highlighted_terms=highlighted_terms,
        classifier_assessment=classifier_assessment,
    )
