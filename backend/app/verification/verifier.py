"""Offline, explainable verification engine for forwarded government scheme messages (R1).

Designed as a stateless service function (`verify_forwarded_message`) so FastAPI routes,
future screenshot OCR pipelines, and Telegram/WhatsApp bots can call the exact same verifier.
"""

from __future__ import annotations

import re
from urllib.parse import urlparse

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.ai.context_builder import (
    _score_scheme_match,
    _tokenize,
    build_scheme_context_from_orm,
    pick_localized_field,
)
from app.ai.types import GroundedSchemeContext, GroundedSource
from app.models import EligibilityRule, RequiredDocument, Scheme
from app.verification.claim_analyzer import analyze_claims
from app.verification.classifier import ClassifierPrediction, get_classifier_for_contexts
from app.verification.enums import (
    ClaimCheckStatus,
    ConfidenceLevel,
    IndicatorSeverity,
    MessageChannel,
    UrlTrustStatus,
    VerificationVerdict,
)
from app.verification.normalizer import (
    MAX_MESSAGE_LENGTH,
    MIN_MESSAGE_LENGTH,
    normalize_for_analysis,
    redact_sensitive_text,
    sanitize_forwarded_message,
)
from app.verification.phrase_analyzer import analyze_phrases
from app.verification.types import (
    ClassifierAssessment,
    EvidenceBreakdown,
    HighlightSpan,
    MatchedSchemeSummary,
    MessageVerificationResult,
    RiskBreakdown,
    VerificationIndicator,
    VerificationLanguage,
)
from app.verification.url_analyzer import analyze_urls, extract_urls, find_schemes_from_urls


class SchemeNotFoundError(LookupError):
    """Raised when an explicitly requested scheme_slug is not in the database."""

# Tokens too generic in forwarded Telugu/English welfare chatter to select a scheme alone.
_VERIFY_GENERIC_TOKENS = frozenset(
    {
        "పీఎం",
        "ఏపీ",
        "పథకం",
        "పథకాలు",
        "పథక",
        "పథకానికి",
        "యోజన",
        "స్కీమ్",
        "ప్రభుత్వ",
        "బ్యాంకు",
        "బ్యాంక్",
        "ఖాతా",
        "ఖాతాలో",
        "ఆధార్",
        "రైతు",
        "రైతులు",
        "రైతుల",
        "రైతులకు",
        "సహాయం",
        "సమాచారం",
        "ప్రయోజనం",
        "వాయిదా",
        "అధికారిక",
        "పెన్షన్",
        "డబ్బు",
        "డబ్బులు",
        "ప్రధానమంత్రి",
        "पीएम",
        "योजना",
        "सरकारी",
        "खाता",
        "बैंक",
        "आधार",
        "पेंशन",
        "सहायता",
        "पैसा",
        "पैसे",
        "प्रधानमंत्री",
    }
)

_SCHEME_IDENTITY_ALIASES: tuple[tuple[str, str], ...] = (
    ("pm-kisan", "pm-kisan"),
    ("pm kisan", "pm-kisan"),
    ("pmkisan", "pm-kisan"),
    ("kisan samman nidhi", "pm-kisan"),
    ("पीएम किसान", "pm-kisan"),
    ("पीएम-किसान", "pm-kisan"),
    ("किसान सम्मान निधि", "pm-kisan"),
    ("పీఎం కిసాన్", "pm-kisan"),
    ("పిఎం కిసాన్", "pm-kisan"),
    ("పీఎం-కిసాన్", "pm-kisan"),
    ("పిఎం-కిసాన్", "pm-kisan"),
    ("కిసాన్ సమ్మాన్", "pm-kisan"),
    ("jnanabhumi", "ap-post-matric-scholarship-rtf-mtf"),
    ("vidya deevena", "ap-post-matric-scholarship-rtf-mtf"),
    ("vasathi deevena", "ap-post-matric-scholarship-rtf-mtf"),
    ("post-matric scholarship", "ap-post-matric-scholarship-rtf-mtf"),
    ("post matric scholarship", "ap-post-matric-scholarship-rtf-mtf"),
    ("జ్ఞానభూమి", "ap-post-matric-scholarship-rtf-mtf"),
    ("విద్యాదీవెన", "ap-post-matric-scholarship-rtf-mtf"),
    ("వసతిదీవెన", "ap-post-matric-scholarship-rtf-mtf"),
    ("పోస్ట్-మెట్రిక్ స్కాలర్", "ap-post-matric-scholarship-rtf-mtf"),
    ("jan dhan", "pmjdy"),
    ("jandhan", "pmjdy"),
    ("जन धन", "pmjdy"),
    ("जन-धन", "pmjdy"),
    ("జన్ ధన్", "pmjdy"),
    ("jeevan jyoti", "pmjjby"),
    ("जीवन ज्योति", "pmjjby"),
    ("జీవన్ జ్యోతి", "pmjjby"),
    ("suraksha bima", "pmsby"),
    ("सुरक्षा बीमा", "pmsby"),
    ("సురక్షా బీమా", "pmsby"),
    ("atal pension", "atal-pension-yojana"),
    ("अटल पेंशन", "atal-pension-yojana"),
    ("అటల్ పెన్షన్", "atal-pension-yojana"),
    ("sukanya samriddhi", "sukanya-samriddhi-yojana"),
    ("सुकन्या समृद्धि", "sukanya-samriddhi-yojana"),
    ("సుకన్య సమృద్ధి", "sukanya-samriddhi-yojana"),
    ("ujjwala", "pm-ujjwala-yojana"),
    ("उज्ज्वला", "pm-ujjwala-yojana"),
    ("ఉజ్వల", "pm-ujjwala-yojana"),
    ("svanidhi", "pm-svanidhi"),
    ("pm svanidhi", "pm-svanidhi"),
    ("स्वनिधि", "pm-svanidhi"),
    ("స్వనిధి", "pm-svanidhi"),
    ("vishwakarma", "pm-vishwakarma"),
    ("विश्वकर्मा", "pm-vishwakarma"),
    ("విశ్వకర్మ", "pm-vishwakarma"),
    ("mudra", "pm-mudra-yojana"),
    ("मुद्रा", "pm-mudra-yojana"),
    ("ముద్రా", "pm-mudra-yojana"),
    ("surya ghar", "pm-surya-ghar"),
    ("muft bijli", "pm-surya-ghar"),
    ("सूर्य घर", "pm-surya-ghar"),
    ("సూర్య ఘర్", "pm-surya-ghar"),
    ("mgnrega", "mgnrega"),
    ("mnrega", "mgnrega"),
    ("मनरेगा", "mgnrega"),
    ("ఉపాధి హామీ", "mgnrega"),
    ("senior citizen savings", "senior-citizen-savings-scheme"),
    ("सीनियर सिटीजन सेविंग्स", "senior-citizen-savings-scheme"),
    ("సీనియర్ సిటిజన్ సేవింగ్స్", "senior-citizen-savings-scheme"),
    ("ntr bharosa", "ap-ntr-bharosa-pension"),
    ("ఎన్టీఆర్ భరోసా", "ap-ntr-bharosa-pension"),
    ("deepam 2", "ap-deepam-2-free-lpg"),
    ("deepam 2.0", "ap-deepam-2-free-lpg"),
    ("దీపం 2", "ap-deepam-2-free-lpg"),
    ("talliki vandanam", "ap-talliki-vandanam"),
    ("thalliki vandanam", "ap-talliki-vandanam"),
    ("తల్లికి వందనం", "ap-talliki-vandanam"),
    ("stree shakti", "ap-stree-shakti-free-bus"),
    ("apsrtc free bus", "ap-stree-shakti-free-bus"),
    ("స్త్రీ శక్తి", "ap-stree-shakti-free-bus"),
    ("annadata sukhibhava", "ap-annadata-sukhibhava"),
    ("annadatha sukhibhava", "ap-annadata-sukhibhava"),
    ("అన్నదాత సుఖీభవ", "ap-annadata-sukhibhava"),
    ("vaidya seva", "ap-dr-ntr-vaidya-seva"),
    ("vaidyaseva", "ap-dr-ntr-vaidya-seva"),
    ("aarogyasri", "ap-dr-ntr-vaidya-seva"),
    ("వైద్యసేవ", "ap-dr-ntr-vaidya-seva"),
    ("ap rice card", "ap-epds-rice-card"),
    ("rice card", "ap-epds-rice-card"),
    ("రైస్ కార్డు", "ap-epds-rice-card"),
)

_ACRONYM_TO_SLUG: dict[str, str] = {
    "pmjdy": "pmjdy",
    "pmjjby": "pmjjby",
    "pmsby": "pmsby",
    "apy": "atal-pension-yojana",
    "ssy": "sukanya-samriddhi-yojana",
    "pmuy": "pm-ujjwala-yojana",
    "pmmy": "pm-mudra-yojana",
    "nrega": "mgnrega",
    "scss": "senior-citizen-savings-scheme",
    "epds": "ap-epds-rice-card",
}
_ACRONYM_ALIAS_RE = re.compile(
    r"(?i)\b(" + "|".join(_ACRONYM_TO_SLUG.keys()) + r")\b"
)

_CYBER_SAFETY_ADVISORY_RE = re.compile(
    r"(?i)(?:\b(?:never\s+(?:pay|share|send)|do\s+not\s+(?:pay|share|send)|don't\s+(?:pay|share|send)|"
    r"report\s+(?:suspected\s+)?(?:cyber\s+)?fraud|helpline\s+1930|cybercrime\.gov\.in|beware\s+of\s+(?:fake|scam)|"
    r"cyber\s*(?:alert|safety|savdhani|warning)|jagratta\s*tip|"
    r"evariki\s+otp\s+(?:ivvakandi|share\s+cheyakandi)|"
    r"kisi\s+ko\s+otp\s+mat\s+(?:do|share|bhejo|batao)|"
    r"1930\s+(?:lo|par)\s+(?:report|call|shikayat)|"
    r"mat\s+(?:share|bhejo|do|karo|bharo)|nahi\s+(?:lagta|lagti|chahiye)|"
    r"share\s+cheyakandi|pay\s+cheyakandi|ivvakandi|pampakandi|cheyavaddu)\b|"
    r"భద్రతా\s*సూచన|సైబర్\s*(?:జాగ్రత్త|నేరం|హెచ్చరిక)|ప్రజా\s*హెచ్చరిక|"
    r"(?:ఎప్పుడూ\s*)?(?:చెప్పవద్దు|చెప్పకండి|చేయవద్దు|చేయకండి|పంపవద్దు|పంపకండి|"
    r"చెల్లించవద్దు|చెల్లించకండి|షేర్\s*చేయవద్దు|షేర్\s*చేయకండి|నమ్మకండి)|"
    r"1930\s*(?:కి|కు)\s*(?:కాల్|ఫిర్యాదు|తెలియజేయండి)|"
    r"सतर्कता\s*संदेश|सुरक्षा\s*(?:चेतावनी|सूचना|संदेश)|सावधान(?:ी)?\s*(?:संदेश|सूचना)|"
    r"कभी\s*(?:न|मत|भी\s*न)\s*(?:दें|भेजें|करें|साझा|बताएं|भरें)|"
    r"(?<!\S)(?:न|मत)\s+(?:बताएं|भरें|दें|भेजें|साझा\s*करें|शेयर\s*करें|डालें|व्हाट्स\s*[एऐ]प\s*करें)|"
    r"जरूरत\s*नहीं|ज़रूरत\s*नहीं|आवश्यकता\s*नहीं|"
    r"साझा\s*(?:न|मत)\s*करें|व्हाट्स\s*[एऐ]प\s*(?:न|मत)\s*करें|"
    r"(?:हेल्पलाइन\s*)?1930\s*पर(?:\s*(?:कॉल|रिपोर्ट|शिकायत|करें))?|"
    r"शिकायत\s*(?:हेल्पलाइन\s*)?1930|साइबर\s*(?:धोखाधड़ी|अपराध|क्राइम))"
)


def _is_pure_cyber_safety_advisory(
    analysis_text: str,
    phrase_findings,
    url_findings,
) -> bool:
    """True only for clean cyber-safety advisories with zero scam phrases or suspicious URLs."""
    if phrase_findings:
        return False
    if any(u.is_suspicious for u in url_findings):
        return False
    return bool(_CYBER_SAFETY_ADVISORY_RE.search(analysis_text))

_VERIFICATION_DISCLAIMER_EN = (
    "Explainable rule- and database-backed verification only; this verdict does not guarantee "
    "government sanction or replace official portal announcements. Check cited .gov.in portals directly."
)
_VERIFICATION_DISCLAIMER_TE = (
    "ఇది నిబంధనలు మరియు డేటాబేస్ ఆధారిత వివరణ మాత్రమే; ఇది ప్రభుత్వ ఆమోదానికి హామీ ఇవ్వదు. "
    "ఎల్లప్పుడూ దిగువ ఇచ్చిన అధికారిక .gov.in పోర్టల్‌లో తనిఖీ చేయండి."
)
_VERIFICATION_DISCLAIMER_HI = (
    "यह केवल नियम और डेटाबेस आधारित व्याख्या है; यह सरकारी स्वीकृति की गारंटी नहीं देती। "
    "हमेशा नीचे दिए गए आधिकारिक .gov.in पोर्टल पर सीधे जांच करें।"
)
_RISK_NOTE = (
    "Signal-based risk index (0-100) derived from deterministic URL, phrase, claim, and advisory "
    "classifier checks; this is NOT a statistical probability of fraud and never grants LIKELY_GENUINE on its own."
)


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

    url_matched = find_schemes_from_urls(raw_urls, all_contexts)
    url_matched_slugs = {ctx.slug for ctx in url_matched}

    # Count schemes per official portal hostname so shared portals (e.g. jansuraksha.gov.in,
    # nsiindia.gov.in, gramawardsachivalayam.ap.gov.in) do not override explicit scheme aliases.
    portal_host_counts: dict[str, int] = {}
    for ctx in all_contexts:
        if ctx.official_url:
            host = (urlparse(ctx.official_url).hostname or "").lower().removeprefix("www.")
            if host:
                portal_host_counts[host] = portal_host_counts.get(host, 0) + 1

    lowered = message_text.lower()
    raw_tokens = _tokenize(lowered)
    filtered_tokens = {
        tok
        for tok in raw_tokens
        if tok not in _VERIFY_GENERIC_TOKENS
        and not any(tok.startswith(noise) for noise in _VERIFY_GENERIC_TOKENS if len(noise) >= 4)
    }

    alias_bonus_slugs: set[str] = set()
    for alias, target_slug in _SCHEME_IDENTITY_ALIASES:
        if alias in lowered:
            alias_bonus_slugs.add(target_slug)
    for acr_match in _ACRONYM_ALIAS_RE.finditer(lowered):
        mapped_slug = _ACRONYM_TO_SLUG.get(acr_match.group(1).lower())
        if mapped_slug:
            alias_bonus_slugs.add(mapped_slug)

    def _uses_only_shared_portal(ctx: GroundedSchemeContext) -> bool:
        if not ctx.official_url:
            return False
        host = (urlparse(ctx.official_url).hostname or "").lower().removeprefix("www.")
        return portal_host_counts.get(host, 0) > 1

    scored: list[tuple[int, GroundedSchemeContext]] = []
    for ctx in all_contexts:
        score = 0
        # Only grant full URL precedence when the portal is unique OR no conflicting explicit alias exists.
        if ctx.slug in url_matched_slugs and not (
            _uses_only_shared_portal(ctx) and alias_bonus_slugs and ctx.slug not in alias_bonus_slugs
        ):
            score += 12
        if ctx.slug in alias_bonus_slugs:
            score += 8
        if filtered_tokens:
            score += _score_scheme_match(ctx, lowered, filtered_tokens)
        if score > 0 and not (
            _uses_only_shared_portal(ctx) and alias_bonus_slugs and ctx.slug not in alias_bonus_slugs
        ):
            scored.append((score, ctx))

    if not scored:
        return ()

    scored.sort(key=lambda pair: (-pair[0], pair[1].slug))
    top_score = scored[0][0]
    cutoff = max(3, int(top_score * 0.7)) if top_score >= 6 else max(2, top_score // 2)
    matched = [
        ctx
        for score, ctx in scored
        if score >= cutoff or (ctx.slug in url_matched_slugs and not _uses_only_shared_portal(ctx)) or ctx.slug in alias_bonus_slugs
    ]
    return tuple(sorted(matched, key=lambda c: c.slug))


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
        names = ", ".join(
            f"{c.name_en} [{c.verification_status}, verified {c.last_verified_at.date().isoformat()}]"
            if c.last_verified_at
            else f"{c.name_en} [{c.verification_status}]"
            for c in matched_schemes
        )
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

    if not url_findings and matched_schemes:
        items.append(
            VerificationIndicator(
                code="no_official_url_present",
                severity=IndicatorSeverity.WARNING,
                title="No Official Portal Link Included",
                detail=(
                    "This message does not include an official .gov.in/.nic.in link. "
                    "Verify any forwarded notice directly on the cited government portal."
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
    has_unverified_claim = any(c.status == ClaimCheckStatus.UNVERIFIED for c in claim_findings)
    has_unverified_external = any(u.status == UrlTrustStatus.UNVERIFIED_EXTERNAL for u in url_findings)

    # 1. Clear fraud / phishing signals take highest priority even if official links appear too.
    #    Note: a URL shortener alone with urgency/warning claims (zero fee/OTP/APK/spoofed domain)
    #    is classified as MISLEADING rather than blindly escalated to LIKELY_FAKE.
    if has_suspicious_domain or has_critical_phrase:
        return VerificationVerdict.LIKELY_FAKE

    # 2. Misleading claims, contradicted DB facts, urgency pressure, or unofficial/short links.
    if (
        has_contradiction
        or has_shortener
        or has_warning_phrase
        or (has_unverified_external and (bool(matched_schemes) or has_unverified_claim))
    ):
        return VerificationVerdict.MISLEADING

    # 3. Genuine ONLY when official portal verification exists, zero suspicious/warning
    #    signals appear, and NO claim check returned UNVERIFIED (critical safety gate).
    has_any_suspicious_url = any(u.is_suspicious for u in url_findings)
    has_official_matched = any(u.status == UrlTrustStatus.OFFICIAL_MATCHED for u in url_findings)
    has_gov_domain = any(u.status == UrlTrustStatus.OFFICIAL_GOV_DOMAIN for u in url_findings)
    has_supported_claim = any(c.status == ClaimCheckStatus.SUPPORTED for c in claim_findings)
    has_verified_scheme = any(c.verification_status == "VERIFIED" for c in matched_schemes)

    if (
        not has_any_suspicious_url
        and not phrase_findings
        and not has_unverified_claim
        and matched_schemes
        and (has_official_matched or (has_gov_domain and has_verified_scheme and has_supported_claim))
    ):
        return VerificationVerdict.LIKELY_GENUINE

    # 4. Insufficient evidence (including unverified claims or URL-less forwards) never defaults to genuine.
    return VerificationVerdict.UNKNOWN_NEEDS_REVIEW


def _build_summary_and_actions(
    verdict: VerificationVerdict,
    *,
    language: VerificationLanguage,
    matched_schemes: tuple[GroundedSchemeContext, ...],
    official_sources: tuple[GroundedSource, ...],
) -> tuple[str, tuple[str, ...]]:
    scheme_names = ", ".join(
        pick_localized_field(c.name_en, c.name_te, "te" if language == "te" else "en")[0]
        for c in matched_schemes
    )
    primary_url = (
        (matched_schemes[0].official_url if matched_schemes else None)
        or (official_sources[0].url if official_sources else None)
    )

    if language == "hi":
        if verdict == VerificationVerdict.LIKELY_GENUINE:
            summary = (
                f"यह संदेश सत्यापित आधिकारिक डेटाबेस रिकॉर्ड ({scheme_names}) से मेल खाता है और इसमें कोई धोखाधड़ी "
                "या फ़िशिंग संकेत नहीं मिले। फिर भी, आवेदन से पहले आधिकारिक पोर्टल पर अंतिम तिथियों की पुष्टि करें।"
            )
        elif verdict == VerificationVerdict.LIKELY_FAKE:
            summary = (
                "चेतावनी: इस संदेश में संदिग्ध लिंक, शुल्क/UPI मांग, OTP/पिन अनुरोध या धोखाधड़ी वाले फ़ॉरवर्ड संकेत मिले हैं। "
                "अनधिकृत लिंक पर क्लिक न करें और व्यक्तिगत या बैंक विवरण साझा न करें।"
            )
        elif verdict == VerificationVerdict.MISLEADING:
            summary = (
                "सावधानी: इस संदेश में सत्यापित डेटाबेस रिकॉर्ड से असंगत दावे, अत्यधिक जल्दबाज़ी का दबाव, "
                "या अनधिकृत/शॉर्ट लिंक मौजूद है।"
            )
        else:
            summary = (
                "इस संदेश की पुष्टि के लिए पर्याप्त सत्यापित प्रमाण या मिलान किया गया आधिकारिक लिंक उपलब्ध नहीं है। "
                "कृपया सीधे आधिकारिक .gov.in पोर्टल पर जांच करें।"
            )
        actions_hi: list[str] = []
        if primary_url:
            actions_hi.append(f"आधिकारिक पोर्टल पर विवरण जांचें: {primary_url}")
        if matched_schemes:
            actions_hi.append(
                f"आवेदन से पहले SchemeProof AI के पात्रता जांच सहायक /schemes/{matched_schemes[0].slug} का उपयोग करें।"
            )
        actions_hi.extend(
            [
                "फ़ॉरवर्ड लिंक या अज्ञात नंबर पर कभी भी पंजीकरण शुल्क, OTP, आधार या बैंक विवरण साझा न करें।",
                "साइबर धोखाधड़ी की शिकायत cybercrime.gov.in या हेल्पलाइन 1930 पर करें।",
            ]
        )
        return summary, tuple(actions_hi)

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


def _compute_risk_and_confidence(
    *,
    verdict: VerificationVerdict,
    matched_schemes: tuple[GroundedSchemeContext, ...],
    url_findings,
    phrase_findings,
    claim_findings,
    prediction: ClassifierPrediction,
    analysis_text: str,
    classifier_escalated: bool,
) -> tuple[int, RiskBreakdown, ConfidenceLevel, str]:
    has_suspicious_domain = any(u.status == UrlTrustStatus.SUSPICIOUS_DOMAIN for u in url_findings)
    has_shortener = any(u.status == UrlTrustStatus.URL_SHORTENER for u in url_findings)
    has_unverified_ext = any(u.status == UrlTrustStatus.UNVERIFIED_EXTERNAL for u in url_findings)
    has_official_matched = any(u.status == UrlTrustStatus.OFFICIAL_MATCHED for u in url_findings)
    critical_count = sum(1 for p in phrase_findings if p.severity == IndicatorSeverity.CRITICAL)
    warning_count = sum(1 for p in phrase_findings if p.severity == IndicatorSeverity.WARNING)
    contradicted_count = sum(1 for c in claim_findings if c.status == ClaimCheckStatus.CONTRADICTED)
    unverified_claim_count = sum(1 for c in claim_findings if c.status == ClaimCheckStatus.UNVERIFIED)

    # 1. URL risk (0–45)
    if has_suspicious_domain:
        url_risk = 45
    elif has_shortener:
        url_risk = 35 if (warning_count or contradicted_count or unverified_claim_count) else 25
    elif has_unverified_ext:
        url_risk = 20
    elif not url_findings and matched_schemes:
        url_risk = 10
    else:
        url_risk = 0

    # 2. Phrase risk (0–45)
    phrase_risk = 0
    if critical_count:
        phrase_risk = min(45, 40 + (critical_count - 1) * 5)
    elif warning_count:
        phrase_risk = min(35, 20 + (warning_count - 1) * 8)

    # 3. Claim risk (0–35)
    claim_risk = min(35, contradicted_count * 25 + min(20, unverified_claim_count * 12))

    # 4. Advisory ML risk (0–15), suppressed only on pure negated cyber-safety advisories.
    classifier_risk = 0
    if not _is_pure_cyber_safety_advisory(analysis_text, phrase_findings, url_findings):
        if prediction.predicted_label == "LIKELY_FAKE" and prediction.confidence >= 0.85:
            classifier_risk = 15
        elif prediction.predicted_label == "LIKELY_FAKE" and prediction.confidence >= 0.65:
            classifier_risk = 8
        elif prediction.predicted_label == "MISLEADING" and prediction.confidence >= 0.80:
            classifier_risk = 8

    raw_total = min(100, url_risk + phrase_risk + claim_risk + classifier_risk)
    if verdict == VerificationVerdict.LIKELY_FAKE:
        total_risk = max(70, raw_total)
    elif verdict == VerificationVerdict.MISLEADING:
        total_risk = max(35, min(69, raw_total))
    elif verdict == VerificationVerdict.LIKELY_GENUINE:
        total_risk = min(15, raw_total)
    else:
        total_risk = max(10, min(55, raw_total))

    breakdown = RiskBreakdown(
        url_risk=url_risk,
        phrase_risk=phrase_risk,
        claim_risk=claim_risk,
        classifier_risk=classifier_risk,
        total_risk=total_risk,
        note=_RISK_NOTE,
    )

    # Verdict confidence (separate from risk score and ML probability).
    if verdict == VerificationVerdict.LIKELY_FAKE:
        if has_suspicious_domain or critical_count:
            return (
                total_risk,
                breakdown,
                ConfidenceLevel.HIGH,
                "Supported by high-severity deterministic domain or scam-phrase indicators.",
            )
        reason = (
            "Escalated by high-confidence offline risk classifier without critical phrase matches."
            if classifier_escalated
            else "Driven by a shortened URL combined with warning or contradicted claim signals."
        )
        return total_risk, breakdown, ConfidenceLevel.MEDIUM, reason

    if verdict == VerificationVerdict.LIKELY_GENUINE:
        has_verified_scheme = all(c.verification_status == "VERIFIED" for c in matched_schemes)
        if has_official_matched and has_verified_scheme:
            return (
                total_risk,
                breakdown,
                ConfidenceLevel.HIGH,
                "Matches verified database scheme portal and claims with zero suspicious indicators.",
            )
        return (
            total_risk,
            breakdown,
            ConfidenceLevel.MEDIUM,
            "Matches an official government domain, though one or more matched schemes have pending NEEDS_REVIEW rules.",
        )

    if verdict == VerificationVerdict.MISLEADING:
        signal_count = warning_count + contradicted_count + (1 if (has_shortener or has_unverified_ext) else 0)
        if contradicted_count or signal_count >= 2:
            return (
                total_risk,
                breakdown,
                ConfidenceLevel.HIGH,
                "Directly contradicted by verified database facts or multiple misleading indicators.",
            )
        return (
            total_risk,
            breakdown,
            ConfidenceLevel.MEDIUM,
            "Flagged by a single urgency, shortener, or unverified external link indicator.",
        )

    return (
        total_risk,
        breakdown,
        ConfidenceLevel.LOW,
        "Insufficient verified evidence or official link proof to confirm or refute this message.",
    )


def _build_highlight_spans(
    redacted_text: str,
    *,
    phrase_findings,
    url_findings,
    claim_findings,
) -> tuple[HighlightSpan, ...]:
    """Locate non-overlapping highlight spans directly inside redacted_text."""
    candidates: list[HighlightSpan] = []
    severity_rank = {
        IndicatorSeverity.CRITICAL: 3,
        IndicatorSeverity.WARNING: 2,
        IndicatorSeverity.POSITIVE: 1,
    }

    def _add_match(target: str, *, code: str, category: str, severity: IndicatorSeverity, reason: str) -> None:
        cleaned_target = target.strip()
        if not cleaned_target:
            return
        match = re.search(re.escape(cleaned_target), redacted_text, re.IGNORECASE)
        if not match or match.start() == match.end():
            return
        candidates.append(
            HighlightSpan(
                start=match.start(),
                end=match.end(),
                text=redacted_text[match.start() : match.end()],
                code=code,
                category=category,
                severity=severity,
                reason=reason,
            )
        )

    for phrase in phrase_findings:
        _add_match(
            phrase.matched_phrase,
            code=phrase.code,
            category=phrase.category,
            severity=phrase.severity,
            reason=phrase.reason,
        )

    for url_item in url_findings:
        if not url_item.is_suspicious:
            continue
        sev = (
            IndicatorSeverity.CRITICAL
            if url_item.status == UrlTrustStatus.SUSPICIOUS_DOMAIN
            else IndicatorSeverity.WARNING
        )
        _add_match(
            redact_sensitive_text(url_item.url),
            code=f"url_{url_item.status.value.lower()}",
            category="Suspicious / Unverified Link",
            severity=sev,
            reason=url_item.reason,
        )

    for claim in claim_findings:
        if claim.status != ClaimCheckStatus.CONTRADICTED:
            continue
        _add_match(
            redact_sensitive_text(claim.claimed_text),
            code=f"claim_{claim.claim_type}_contradicted",
            category="Contradicted Claim",
            severity=IndicatorSeverity.WARNING,
            reason=claim.reason,
        )

    candidates.sort(key=lambda sp: (sp.start, -severity_rank[sp.severity], -(sp.end - sp.start)))
    accepted: list[HighlightSpan] = []
    for sp in candidates:
        if accepted and sp.start < accepted[-1].end:
            continue
        accepted.append(sp)
    accepted.sort(key=lambda sp: sp.start)
    return tuple(accepted)


def _build_evidence_breakdown(
    *,
    verdict: VerificationVerdict,
    language: VerificationLanguage,
    matched_schemes: tuple[GroundedSchemeContext, ...],
    url_findings,
    phrase_findings,
    claim_findings,
    risk_score: int,
    prediction: ClassifierPrediction,
    confidence_level: ConfidenceLevel,
    classifier_escalated: bool,
) -> EvidenceBreakdown:
    detected: list[str] = []
    inferred: list[str] = []
    missing: list[str] = []
    uncertainty: list[str] = []

    for u in url_findings:
        if u.status == UrlTrustStatus.OFFICIAL_MATCHED:
            detected.append(
                f"Official portal matched: {u.host}"
                + (f" ({u.matched_scheme_slug})" if u.matched_scheme_slug else "")
            )
        elif u.status == UrlTrustStatus.OFFICIAL_GOV_DOMAIN:
            detected.append(f"Official Indian government domain observed: {u.host}")
        elif u.status == UrlTrustStatus.SUSPICIOUS_DOMAIN:
            detected.append(f"Suspicious domain detected: {u.host} — {u.reason}")
        elif u.status == UrlTrustStatus.URL_SHORTENER:
            detected.append(f"Shortened/redirect link hides destination: {u.host}")
        else:
            detected.append(f"Unverified external link observed: {u.host}")

    for p in phrase_findings:
        detected.append(
            f"[{p.severity.value}] {p.category}: '{p.matched_phrase}'"
        )

    for c in claim_findings:
        src_suffix = f" [source: {c.source_key}]" if c.source_key else ""
        if c.status == ClaimCheckStatus.SUPPORTED:
            detected.append(f"Supported claim ({c.claim_type}): {c.claimed_text}{src_suffix}")
        elif c.status == ClaimCheckStatus.CONTRADICTED:
            detected.append(f"Contradicted claim ({c.claim_type}): {c.claimed_text}{src_suffix} — {c.reason}")
        else:
            missing.append(f"Unverified claim ({c.claim_type}): {c.claimed_text} — needs official portal check.")

    if not detected:
        if language == "hi":
            detected.append("कोई प्रत्यक्ष धोखाधड़ी संकेत या सत्यापित आधिकारिक पोर्टल लिंक नहीं मिला।")
        elif language == "te":
            detected.append("ప్రత్యక్ష మోసపూరిత సూచనలు లేదా ధృవీకరించిన అధికారిక పోర్టల్ లింక్ కనిపించలేదు.")
        else:
            detected.append("No direct fraud indicators or matched official portal links were observed in the message.")

    if language == "hi":
        inferred.append(
            f"निर्णय: {verdict.value} | जोखिम सूचकांक: {risk_score}/100 | विश्वास स्तर: {confidence_level.value}."
        )
        inferred.append(
            f"सहायक ऑफ़लाइन मॉडल ({prediction.model_name or 'classifier'}) अनुमान: {prediction.predicted_label} ({prediction.confidence * 100:.1f}% मॉडल स्कोर)।"
        )
    elif language == "te":
        inferred.append(
            f"తీర్పు: {verdict.value} | రిస్క్ సూచిక: {risk_score}/100 | విశ్వాస స్థాయి: {confidence_level.value}."
        )
        inferred.append(
            f"సహాయక ఆఫ్‌లైన్ మోడల్ ({prediction.model_name or 'classifier'}) అంచనా: {prediction.predicted_label} ({prediction.confidence * 100:.1f}% మోడల్ స్కోరు)."
        )
    else:
        inferred.append(
            f"Verdict: {verdict.value} | Signal risk index: {risk_score}/100 | Verdict confidence: {confidence_level.value}."
        )
        inferred.append(
            f"Advisory offline ML ({prediction.model_name or 'classifier'}) signal: "
            f"{prediction.predicted_label} ({prediction.confidence * 100:.1f}% model score)."
        )

    if classifier_escalated:
        inferred.append(
            "Escalated from UNKNOWN_NEEDS_REVIEW to LIKELY_FAKE by high-confidence offline ML risk pattern without deterministic critical phrase match."
        )
    if any(u.status == UrlTrustStatus.SUSPICIOUS_DOMAIN for u in url_findings):
        inferred.append("Unofficial/spoofed or form-builder domains strongly raise phishing and credential-theft risk.")
    if any(u.status == UrlTrustStatus.URL_SHORTENER for u in url_findings):
        inferred.append("Shortened URLs mask the final host and prevent pre-click verification.")
    if any(p.severity == IndicatorSeverity.CRITICAL for p in phrase_findings):
        inferred.append("Critical payment/OTP/APK/impersonation cues indicate high financial or privacy risk.")

    if not matched_schemes:
        missing.append("No matching scheme found in the 21-scheme verified catalog.")
    elif any(c.verification_status != "VERIFIED" for c in matched_schemes):
        partial_names = ", ".join(c.name_en for c in matched_schemes if c.verification_status != "VERIFIED")
        missing.append(f"Matched scheme(s) contain NEEDS_REVIEW rules pending official orders: {partial_names}.")
    if not url_findings:
        missing.append("No URL was present in the message to cross-check against official .gov.in/.nic.in portals.")
    elif not any(u.status in (UrlTrustStatus.OFFICIAL_MATCHED, UrlTrustStatus.OFFICIAL_GOV_DOMAIN) for u in url_findings):
        missing.append("No verified official .gov.in/.nic.in URL was cited in the message.")
    if not missing:
        if language == "hi":
            missing.append("इस संदेश के दावों के संदर्भ में डेटाबेस में कोई प्रमुख साक्ष्य अंतर नहीं मिला।")
        elif language == "te":
            missing.append("ఈ సందేశంలోని దావాలకు సంబంధించి డేటాబేస్‌లో ప్రధాన ఆధారాల లోటు కనిపించలేదు.")
        else:
            missing.append("No major evidence gap detected against seeded scheme records for the claims present.")

    if language == "hi":
        uncertainty.append("यह उपकरण लाइव सरकारी समय-सीमा, SMS प्रेषक की पहचान या वास्तविक समय की घोषणाओं की पुष्टि नहीं कर सकता।")
        uncertainty.append("ऑफ़लाइन ML स्कोर एक सिंथेटिक-प्रधान प्रशिक्षण डेटासेट से लिए गए हैं; इन्हें वास्तविक दुनिया की सटीकता या संभावना न मानें।")
        score_interpretation = (
            "जोखिम स्कोर (0–100) एक नियम-आधारित गंभीरता सूचकांक है, जबकि ML प्रतिशत केवल सहायक मॉडल स्कोर है—"
            "ये दोनों वास्तविक दुनिया में धोखाधड़ी की प्रमाणित संभावना (probability) नहीं हैं।"
        )
    elif language == "te":
        uncertainty.append("ఈ సాధనం లైవ్ ప్రభుత్వ గడువులు, SMS పంపిన వారి అసలు గుర్తింపు లేదా తక్షణ ప్రకటనలను ధృవీకరించలేదు.")
        uncertainty.append("ఆఫ్‌లైన్ ML స్కోర్లు సింథటిక్ ఉదాహరణలు ఎక్కువగా ఉన్న శిక్షణ సెట్ నుండి వచ్చాయి; ఇవి నిజ-ప్రపంచ సంభావ్యత కాదు.")
        score_interpretation = (
            "రిస్క్ స్కోరు (0–100) నిబంధనల ఆధారిత తీవ్రత సూచిక మాత్రమే; ML శాతం సహాయక మోడల్ స్కోరు మాత్రమే—"
            "ఇవి రెండూ నిజ-ప్రపంచ మోసం సంభావ్యత (calibrated field probability) కాదు."
        )
    else:
        uncertainty.append("Cannot verify live portal deadlines, sender SMS/WhatsApp identity, or announcements published after the database snapshot.")
        uncertainty.append("Offline ML scores come from a curated, synthetic-heavy split; real-world field accuracy is not guaranteed.")
        score_interpretation = (
            "Risk score (0–100) is an additive heuristic severity index combining URL, phrase, claim, and advisory ML signals. "
            "Neither the risk score nor the ML percentage represents a calibrated real-world probability of fraud, "
            "and high/low scores alone never grant LIKELY_GENUINE."
        )

    if any(u.status == UrlTrustStatus.URL_SHORTENER for u in url_findings):
        uncertainty.append("Shortened link destination was NOT fetched or expanded offline.")

    return EvidenceBreakdown(
        detected_evidence=tuple(detected),
        inferred_risk=tuple(inferred),
        missing_evidence=tuple(missing),
        uncertainty_notes=tuple(uncertainty),
        score_interpretation=score_interpretation,
    )


def verify_forwarded_message(
    session: Session,
    message_text: str,
    *,
    channel: MessageChannel = MessageChannel.WHATSAPP,
    language: VerificationLanguage = "en",
    scheme_slug: str | None = None,
    classifier=None,
) -> MessageVerificationResult:
    """Deterministically verify a pasted forwarded message (or OCR/bot text) offline against DB records."""
    cleaned = sanitize_forwarded_message(message_text)
    analysis_text = normalize_for_analysis(cleaned)
    redacted_text = redact_sensitive_text(analysis_text)
    all_contexts = _load_active_scheme_contexts(session)
    raw_urls = extract_urls(analysis_text)
    matched_schemes = _resolve_matched_schemes(
        analysis_text,
        raw_urls,
        all_contexts,
        scheme_slug=scheme_slug,
    )

    url_findings = analyze_urls(raw_urls, matched_schemes, all_contexts)
    phrase_findings = analyze_phrases(analysis_text, matched_schemes)
    claim_findings = analyze_claims(analysis_text, matched_schemes)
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

    clf = classifier if classifier is not None else get_classifier_for_contexts(all_contexts)
    prediction = clf.predict(
        analysis_text,
        matched_contexts=matched_schemes,
        all_contexts=all_contexts,
        url_findings=url_findings,
        phrase_findings=phrase_findings,
        claim_findings=claim_findings,
    )

    # Classifier never overrides LIKELY_GENUINE or grants genuineness without DB proof;
    # it may flag uncategorized high-confidence scam patterns when R1 returns UNKNOWN_NEEDS_REVIEW,
    # unless the text is a negated cyber-safety advisory warning citizens against fraud.
    classifier_escalated = False
    if (
        verdict == VerificationVerdict.UNKNOWN_NEEDS_REVIEW
        and prediction.predicted_label == "LIKELY_FAKE"
        and prediction.confidence >= 0.90
        and len(prediction.top_risk_terms) >= 2
        and not _is_pure_cyber_safety_advisory(analysis_text, phrase_findings, url_findings)
    ):
        classifier_escalated = True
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

    risk_score, risk_breakdown, confidence_level, confidence_reason = _compute_risk_and_confidence(
        verdict=verdict,
        matched_schemes=matched_schemes,
        url_findings=url_findings,
        phrase_findings=phrase_findings,
        claim_findings=claim_findings,
        prediction=prediction,
        analysis_text=analysis_text,
        classifier_escalated=classifier_escalated,
    )
    highlight_spans = _build_highlight_spans(
        redacted_text,
        phrase_findings=phrase_findings,
        url_findings=url_findings,
        claim_findings=claim_findings,
    )

    highlighted_terms = _collect_highlighted_terms(verdict, phrase_findings, prediction)
    classifier_assessment = ClassifierAssessment(
        predicted_label=prediction.predicted_label,
        confidence=prediction.confidence,
        probabilities=dict(prediction.probabilities),
        top_risk_terms=prediction.top_risk_terms,
        train_sample_count=clf.train_size,
        model_name=prediction.model_name,
        calibration_note=prediction.calibration_note,
    )
    evidence_breakdown = _build_evidence_breakdown(
        verdict=verdict,
        language=language,
        matched_schemes=matched_schemes,
        url_findings=url_findings,
        phrase_findings=phrase_findings,
        claim_findings=claim_findings,
        risk_score=risk_score,
        prediction=prediction,
        confidence_level=confidence_level,
        classifier_escalated=classifier_escalated,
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
        "Determined offline using explainable domain checks, EN/TE/HI fraud-phrase rules, "
        "SQLAlchemy verified scheme comparison, and an 80%-split-trained offline risk classifier "
        "(no external AI verdict or unverified dataset claims)."
    )
    if language == "te":
        disclaimer = _VERIFICATION_DISCLAIMER_TE
    elif language == "hi":
        disclaimer = _VERIFICATION_DISCLAIMER_HI
    else:
        disclaimer = _VERIFICATION_DISCLAIMER_EN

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
        disclaimer=disclaimer,
        highlighted_terms=highlighted_terms,
        classifier_assessment=classifier_assessment,
        risk_score=risk_score,
        confidence_level=confidence_level,
        confidence_reason=confidence_reason,
        risk_breakdown=risk_breakdown,
        analyzed_text=redacted_text,
        span_reference="redacted_normalized_text",
        highlight_spans=highlight_spans,
        evidence_breakdown=evidence_breakdown,
    )
