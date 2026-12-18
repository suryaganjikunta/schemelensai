"""Explainable EN/TE suspicious-phrase detection with numeric PII redaction."""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.verification.enums import IndicatorSeverity
from app.verification.types import SuspiciousPhraseFinding

_LONG_DIGITS_RE = re.compile(r"(?:\b\d{4}[\s-]?\d{4}[\s-]?\d{4}\b|\b\d{10,16}\b)")


@dataclass(frozen=True)
class _PhraseRule:
    code: str
    category: str
    severity: IndicatorSeverity
    pattern: re.Pattern[str]
    reason: str


_PHRASE_RULES: tuple[_PhraseRule, ...] = (
    _PhraseRule(
        code="fee_or_upi_demand",
        category="Payment / Fee Scam",
        severity=IndicatorSeverity.CRITICAL,
        pattern=re.compile(
            r"(?i)(?:\b(?:registration|processing|application|verification)\s+fee\b|"
            r"\bpay\s+(?:₹|rs\.?|inr)\s*\d+|"
            r"\b(?:upi|gpay|google\s*pay|phonepe|paytm)\s*(?:id|number|link|to\s+pay|payment)?\b|"
            r"రిజిస్ట్రేషన్\s*ఫీజు|ఫీజు\s*చెల్లించండి|డబ్బు\s*పంపండి)"
        ),
        reason="Demands a registration/processing fee or UPI payment; official welfare schemes do not charge application fees via forwarded payment links.",
    ),
    _PhraseRule(
        code="credential_or_otp_harvest",
        category="Credential / OTP Harvesting",
        severity=IndicatorSeverity.CRITICAL,
        pattern=re.compile(
            r"(?i)(?:\b(?:send|share|enter|provide|verify)\s+(?:your\s+)?(?:otp|atm\s*pin|pin|cvv|bank\s*password)\b|"
            r"\b(?:otp|cvv|atm\s*pin)\s*(?:to\s+claim|for\s+verification|required\s+immediately)\b|"
            r"ఓటీపీ\s*(?:పంపండి|చెప్పండి|షేర్)|పిన్\s*నంబర్)"
        ),
        reason="Requests OTP, ATM PIN, CVV, or banking passwords—a strong indicator of financial phishing.",
    ),
    _PhraseRule(
        code="apk_download_demand",
        category="Malicious APK Sideload",
        severity=IndicatorSeverity.CRITICAL,
        pattern=re.compile(
            r"(?i)(?:\b(?:download|install)\s+(?:the\s+)?(?:[\w.-]+\.apk|apk(?:\s+file|\s+app)?)\b|"
            r"\S+\.apk\b|"
            r"ఏపీకే\s*డౌన్‌లోడ్)"
        ),
        reason="Urges downloading or installing an Android APK outside official app stores or .gov.in portals.",
    ),
    _PhraseRule(
        code="viral_chain_forward",
        category="Chain-Forward Bait",
        severity=IndicatorSeverity.CRITICAL,
        pattern=re.compile(
            r"(?i)(?:\b(?:forward|share|send)\s+(?:this\s+)?(?:message\s+)?(?:to|with)\s+\d+\s+(?:groups?|friends?|contacts?|people)\b|"
            r"గ్రూపులకు\s*(?:ఫార్వర్డ్|షేర్)\s*చేయండి|మందికి\s*షేర్\s*చేయండి)"
        ),
        reason="Requires forwarding the message to multiple WhatsApp/Telegram groups or contacts to unlock benefits—a classic scam pattern.",
    ),
    _PhraseRule(
        code="guaranteed_payout_claim",
        category="Unverified Guarantee",
        severity=IndicatorSeverity.CRITICAL,
        pattern=re.compile(
            r"(?i)(?:\b100%\s*(?:guaranteed|approval|confirmed)\b|"
            r"\binstant\s+(?:bank\s+)?credit\b|"
            r"\bguaranteed\s+(?:government\s+)?approval\b|"
            r"ఖచ్చితంగా\s*వస్తుంది|100%\s*గ్యారెంటీ)"
        ),
        reason="Promises 100% guaranteed approval or instant payout; government sanction depends on official verification.",
    ),
    _PhraseRule(
        code="artificial_urgency",
        category="Urgency / Pressure Tactic",
        severity=IndicatorSeverity.WARNING,
        pattern=re.compile(
            r"(?i)(?:\b(?:last\s+date\s+(?:is\s+)?today|apply\s+before\s+midnight|expires?\s+(?:in\s+\d+\s+hours?|tonight|today)|only\s+today|urgent\s+last\s+chance|final\s+notice\s+today)\b|"
            r"ఈరోజే\s*చివరి\s*తేదీ|వెంటనే\s*దరఖాస్తు\s*చేయండి)"
        ),
        reason="Uses urgent deadline pressure ('today only', 'before midnight') commonly seen in misleading or scam forwards.",
    ),
    _PhraseRule(
        code="universal_or_no_docs_claim",
        category="Exaggerated Eligibility Claim",
        severity=IndicatorSeverity.WARNING,
        pattern=re.compile(
            r"(?i)(?:\b(?:everyone|all\s+citizens|every\s+indian)\s+(?:is\s+eligible|will\s+get|can\s+get)\b|"
            r"\b(?:no\s+documents?\s+(?:required|needed)|without\s+(?:any\s+)?(?:e-?kyc|ekyc|aadhaar|land\s+records?)|no\s+land\s+required)\b|"
            r"అందరికీ\s*(?:వస్తుంది|అర్హత)|ఎలాంటి\s*పత్రాలు\s*అవసరం\s*లేదు)"
        ),
        reason="Claims universal eligibility or states that mandatory documents/e-KYC are not required.",
    ),
    _PhraseRule(
        code="whatsapp_agent_pii_request",
        category="Unofficial Agent PII Harvesting",
        severity=IndicatorSeverity.CRITICAL,
        pattern=re.compile(
            r"(?i)(?:\b(?:send|share|submit|dm|message)\s+(?:your\s+)?(?:aadhaar|pan|bank\s+passbook|passbook|debit\s+card|bank\s+account)[^.!?\n]{0,60}(?:whatsapp|telegram|agent|broker|dm|@\w+)|"
            r"(?:whatsapp|telegram|dm|agent|broker|@\w+)[^.!?\n]{0,60}(?:aadhaar\s+(?:photo|copy|front)|bank\s+passbook|debit\s+card\s+photo)|"
            r"వాట్సాప్[^.!?\n]{0,50}(?:ఆధార్\s*ఫోటో|పాస్‌బుక్)|టెలిగ్రామ్\s*ఏజెంట్)"
        ),
        reason="Asks applicants to send Aadhaar, PAN, passbook, or card details to an unofficial WhatsApp/Telegram agent or DM.",
    ),
    _PhraseRule(
        code="false_exclusion_override",
        category="Misleading Exclusion Override",
        severity=IndicatorSeverity.WARNING,
        pattern=re.compile(
            r"(?i)(?:\b(?:self-?declaration|self-?certified|override[s]?)\b[^.!?\n]{0,60}(?:tax\s*payer|income\s*tax|exclusion|ineligible|constitutional)|"
            r"\b(?:income\s+tax\s+payers?|government\s+officers?|class-?i\s+officers?)\b[^.!?\n]{0,40}\b(?:can\s+(?:still\s+)?(?:claim|register|apply)|qualify\s+for)\b|"
            r"సెల్ఫ్\s*డిక్లరేషన్[^.!?\n]{0,40}(?:డబ్బులు|అర్హత))"
        ),
        reason="Claims excluded categories (such as taxpayers or officers) can bypass statutory scheme exclusions via self-declaration.",
    ),
)


def _redact_numeric_pii(snippet: str) -> str:
    return _LONG_DIGITS_RE.sub("[redacted-digits]", snippet)


def _extract_snippet(text: str, start: int, end: int, radius: int = 35) -> str:
    left = max(0, start - radius)
    right = min(len(text), end + radius)
    raw = " ".join(text[left:right].split())
    redacted = _redact_numeric_pii(raw)
    prefix = "..." if left > 0 else ""
    suffix = "..." if right < len(text) else ""
    return f"{prefix}{redacted}{suffix}"


def analyze_phrases(text: str) -> tuple[SuspiciousPhraseFinding, ...]:
    """Detect and explain suspicious scam or misleading phrases in English and Telugu."""
    findings: list[SuspiciousPhraseFinding] = []
    seen_codes: set[str] = set()

    for rule in _PHRASE_RULES:
        match = rule.pattern.search(text)
        if not match or rule.code in seen_codes:
            continue
        seen_codes.add(rule.code)
        matched_phrase = _redact_numeric_pii(" ".join(match.group(0).split()))
        findings.append(
            SuspiciousPhraseFinding(
                code=rule.code,
                category=rule.category,
                severity=rule.severity,
                matched_phrase=matched_phrase,
                snippet=_extract_snippet(text, match.start(), match.end()),
                reason=rule.reason,
            )
        )

    return tuple(findings)
