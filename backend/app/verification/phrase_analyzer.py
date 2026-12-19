"""Explainable negation-aware EN/TE suspicious-phrase detection with numeric PII redaction."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Sequence

from app.ai.types import GroundedSchemeContext
from app.verification.claim_analyzer import extract_currency_mentions, get_verified_official_charges
from app.verification.enums import IndicatorSeverity
from app.verification.normalizer import redact_sensitive_text
from app.verification.types import SuspiciousPhraseFinding

_CLAUSE_SPLIT_RE = re.compile(r"[.!?\n;:\(\)\[\]।]")
_ADVERSATIVE_SPLIT_RE = re.compile(r"(?i)\b(?:but|however|instead|except)\b|కానీ|అయితే|लेकिन|परंतु|मगर|बल्कि")

# Advisory negation before or after a demand match (e.g., "Never share your OTP", "ఫీజు చెల్లించవద్దు", "ओटीपी न बताएं").
_PRE_NEGATION_RE = re.compile(
    r"(?i)(?:\b(?:never|do\s+not|don't|dont|does\s+not|doesn't|did\s+not|didn't|"
    r"will\s+not|won't|wont|cannot|can't|avoid|stop|beware\s+of|"
    r"warn(?:s|ing|ed)?\s+(?:citizens\s+)?(?:against|about|never\s+to)|"
    r"refuse\s+to|should\s+not|must\s+not|need\s+not|free\s+of\s+cost)\b|"
    r"\b(?:mat\s+(?:share|bhejo|do|karo|bharo|dalo|dena|bhejna|click)|kabhi\s+bhi\s+mat)\b|"
    r"\bno\s+(?:need|requirement)\s+(?:to|for)\b|"
    r"\bwithout\s+(?:charging|demanding|collecting|paying|taking|asking)\b|"
    r"\b(?:charging|collecting)\s+no\b|"
    r"(?:\bno|zero|without\s+any)\s+(?:applicants?\s+)?(?:any\s+)?$|"
    r"ఎప్పుడూ|ఎట్టి\s*పరిస్థితుల్లోనూ|ఎవరికీ|"
    r"कभी\s*(?:नहीं|भी\s*न|मत)|सावधान|धोखाधड़ी\s*से\s*बचें|अधिकारी\s*कभी|बिना\s*(?:शुल्क|फीस)\s*के)"
)
_PRE_URGENCY_CTA_RE = re.compile(
    r"(?i)(?:\b(?:do\s+not|don't|dont)\s+(?:miss|delay|wait|forget|hesitate|ignore)\b|\bnever\s+mind\b)"
)
_POST_NEGATION_RE = re.compile(
    r"(?i)(?:\b(?:is\s+not|are\s+not|is\s+never|are\s+never|never\s+(?:asked|charged|required)|"
    r"not\s+(?:required|charged|asked|collected)|need\s+not\s+be\s+(?:paid|shared|sent))\b|"
    r"\b(?:mat\s+(?:share|bhejo|do|karo|bharo|dalo|dena|bhejna|click)|"
    r"nahi\s+(?:lagta|lagti|chahiye|dena|bhejna|karna|hota)|"
    r"zaroorat\s+nahi|jarurat\s+nahi|"
    r"share\s+cheyakandi|pay\s+cheyakandi|send\s+cheyakandi|click\s+cheyakandi|"
    r"ivvakandi|pampakandi|cheyavaddu|avasaram\s+ledu|ledu\s+ani)\b|"
    r"(?:వద్దు|చేయవద్దు|చేయకండి|పంపవద్దు|పంపకండి|చెప్పవద్దు|చెప్పకండి|చెల్లించవద్దు|చెల్లించకండి|"
    r"అడగరు|తీసుకోరు|అవసరం\s*లేదు|షేర్\s*చేయకండి|షేర్\s*చేయవద్దు)|"
    r"(?:न\s+करें|मत\s+करें|न\s+भेजें|मत\s+भेजें|साझा\s+न\s+करें|साझा\s+मत\s+करें|न\s+दें|मत\s+दें|"
    r"न\s+बताएं|मत\s+बताएं|न\s+भरें|मत\s+भरें|व्हाट्स\s*[एऐ]प\s*(?:न|मत)\s*करें|"
    r"नहीं\s+(?:मांगते|लेते|लगता|लगती)|"
    r"जरूरत\s*नहीं|ज़रूरत\s*नहीं|आवश्यकता\s*नहीं|निःशुल्क\s+है|निशुल्क\s+है|आवश्यक\s+नहीं))"
)


@dataclass(frozen=True)
class _PhraseRule:
    code: str
    category: str
    severity: IndicatorSeverity
    pattern: re.Pattern[str]
    reason: str
    negation_aware: bool = False


_PHRASE_RULES: tuple[_PhraseRule, ...] = (
    _PhraseRule(
        code="fee_or_upi_demand",
        category="Payment / Fee Scam",
        severity=IndicatorSeverity.CRITICAL,
        negation_aware=True,
        pattern=re.compile(
            r"(?i)(?:\b(?:registration|processing|application|verification|kyc|e-?kyc|activation|clearance|portal|file|convenience|handling|hidden)\s+(?:fee|fees|charge|charges|cost)\b|"
            r"\b(?:registration|processing)\s+fee\s+bharo\b|"
            r"\b(?:service|gst)\s+(?:tax|charge|charges|fee)\s+(?:of\s+)?(?:₹|rs\.?|inr)\s*\d+|"
            r"\b(?:token|refundable\s+security)\s+(?:fee|charge|deposit)\s+(?:of\s+)?(?:₹|rs\.?|inr)\s*\d+|"
            r"\bpay\s+(?:₹|rs\.?|inr)\s*\d+|"
            r"\b(?:upi|gpay|google\s*pay|phonepe|paytm)\s*(?:id|number|link|to\s+pay|payment)?\b|"
            r"రిజిస్ట్రేషన్\s*ఫీజు|ప్రాసెసింగ్\s*ఫీజు|ఫీజు\s*చెల్లించండి|శుల్కం\s*చెల్లించండి|డబ్బు\s*పంపండి|"
            r"पंजीकरण\s*(?:शुल्क|फीस)|प्रोसेसिंग\s*(?:शुल्क|फीस)|आवेदन\s*(?:शुल्क|फीस)|सत्यापन\s*(?:शुल्क|फीस)|"
            r"(?:खाता\s*सत्यापन|अकाउंट\s*वेरिफिकेशन|केवाईसी\s*सत्यापन)\s*(?:के\s*लिए\s*)?(?:₹|रु\.?)\s*\d+|"
            r"(?:शुल्क|फीस)\s*(?:भरें|जमा\s*करें|दें)|पैसे\s*(?:भेजें|जमा\s*करें)|यूपीआई\s*(?:से\s*भुगतान|आईडी|पेमेंट))"
        ),
        reason="Demands a registration/processing fee, service tax, hidden charge, or UPI payment; official welfare schemes do not collect fees via forwarded links or agents.",
    ),
    _PhraseRule(
        code="qr_or_upi_collect_scam",
        category="QR / UPI Collect Scam",
        severity=IndicatorSeverity.CRITICAL,
        negation_aware=True,
        pattern=re.compile(
            r"(?i)(?:\b(?:scan|open)\s+(?:the\s+|this\s+)?qr\s*code\s+(?:to|for)\s+(?:receive|claim|get|credit|unlock|verify)\b|"
            r"\b(?:approve|accept)\s+(?:the\s+|this\s+)?upi\s+(?:collect|payment|mandate)\s+request\b|"
            r"\benter\s+(?:your\s+)?upi\s*pin\s+(?:to|for)\s+(?:receive|claim|get|credit)\b|"
            r"డబ్బులు\s*పొందడానికి\s*QR\s*స్కాన్|UPI\s*పిన్\s*నమోదు|"
            r"(?:क्यूआर|QR)\s*कोड\s*स्कैन|यूपीआई\s*पिन\s*(?:डालें|दर्ज\s*करें)|कलेक्ट\s*रिक्वेस्ट\s*(?:स्वीकार|अप्रूव))"
        ),
        reason="Instructs recipients to scan a QR code, approve a UPI collect request, or enter a UPI PIN to 'receive' money—a financial theft trick.",
    ),
    _PhraseRule(
        code="credential_or_otp_harvest",
        category="Credential / OTP Harvesting",
        severity=IndicatorSeverity.CRITICAL,
        negation_aware=True,
        pattern=re.compile(
            r"(?i)(?:\b(?:send|share|enter|provide|verify|forward|reply)\s+(?:with\s+)?(?:your\s+)?(?:otp|atm\s*pin|pin|cvv|bank\s*password)\b|"
            r"\b(?:otp|cvv|atm\s*pin)\s*(?:to\s+claim|for\s+verification|required\s+immediately|bhejo|batao)\b|"
            r"\bpin\s*(?:bhejo|batao)\b|"
            r"ఓటీపీ\s*(?:పంపండి|చెప్పండి|షేర్|ఇవ్వండి)|పిన్\s*నంబర్|"
            r"(?:ओटीपी|O\s*T\s*P|एटीएम\s*पिन|यूपीआई\s*पिन|पिन|सीवीवी|C\s*V\s*V|बैंक\s*पासवर्ड)[^.!?\n।]{0,35}(?:भेजें|बताएं|साझा\s*करें|दर्ज\s*करें|शेयर\s*करें|डालें|डालो|लिखें|व्हाट्स\s*[एऐ]प\s*करें|दें))"
        ),
        reason="Requests OTP, ATM PIN, CVV, or banking passwords—a strong indicator of financial phishing.",
    ),
    _PhraseRule(
        code="apk_download_demand",
        category="Malicious APK Sideload",
        severity=IndicatorSeverity.CRITICAL,
        negation_aware=True,
        pattern=re.compile(
            r"(?i)(?:\b(?:download|install)\s+(?:the\s+)?(?:[\w.-]+\.apk|apk(?:\s+file|\s+app)?)\b|"
            r"\S+\.apk\b|"
            r"ఏపీకే\s*డౌన్‌లోడ్|"
            r"(?:एपीके|APK)\s*(?:फाइल\s*|ऐप\s*)?(?:डाउनलोड|इंस्टॉल)\s*करें)"
        ),
        reason="Urges downloading or installing an Android APK outside official app stores or .gov.in portals.",
    ),
    _PhraseRule(
        code="viral_chain_forward",
        category="Chain-Forward Bait",
        severity=IndicatorSeverity.CRITICAL,
        negation_aware=True,
        pattern=re.compile(
            r"(?i)(?:\b(?:forward|share|send|spread)\s+(?:this\s+)?(?:(?:message|msg|notice|post|alert|link|update|info|video|card)\s+)?(?:to|with|in)\s+(?:at\s+least\s+)?\d+\s+(?:(?:whatsapp|telegram)\s+)?(?:groups?|friends?|contacts?|people|members?|users?)\b|"
            r"\b\d+\s*groups?\s*me(?:in)?\s*(?:forward|share)\s*karo\b|"
            r"గ్రూపులకు\s*(?:ఫార్వర్డ్|షేర్)\s*చేయండి|మందికి\s*(?:షేర్|ఫార్వర్డ్)\s*చేయండి|"
            r"\d+\s*(?:व्हाट्सएप\s*|टेलीग्राम\s*)?(?:ग्रुप|ग्रुपों|दोस्तों|लोगों)\s*(?:में|को)\s*(?:फॉरवर्ड|फ़ॉरवर्ड|शेयर|भेजें)|ग्रुप\s*में\s*शेयर\s*करें)"
        ),
        reason="Requires forwarding the message to multiple WhatsApp/Telegram groups or contacts to unlock benefits—a classic scam pattern.",
    ),
    _PhraseRule(
        code="guaranteed_payout_claim",
        category="Unverified Guarantee",
        severity=IndicatorSeverity.CRITICAL,
        negation_aware=True,
        pattern=re.compile(
            r"(?i)(?:\b100%\s*(?:guaranteed|approval|confirmed)\b|"
            r"\binstant\s+(?:bank\s+)?credit\b|"
            r"\bguaranteed\s+(?:government\s+)?approval\b|"
            r"ఖచ్చితంగా\s*వస్తుంది|100%\s*గ్యారెంటీ|"
            r"100%\s*(?:गारंटी|पक्की\s*मंजूरी)|तुरंत\s*(?:खाते\s*में\s*)?पैसे|पक्का\s*मिलेगा|गारंटीड\s*(?:मंजूरी|पैसा))"
        ),
        reason="Promises 100% guaranteed approval or instant payout; government sanction depends on official verification.",
    ),
    _PhraseRule(
        code="whatsapp_agent_pii_request",
        category="Unofficial Agent PII Harvesting",
        severity=IndicatorSeverity.CRITICAL,
        negation_aware=True,
        pattern=re.compile(
            r"(?i)(?:\b(?:send|share|submit|dm|message)\s+(?:your\s+)?(?:aadhaar|pan|bank\s+passbook|passbook|debit\s+card|bank\s+account)[^.!?\n]{0,60}(?:whatsapp|telegram|agent|broker|dm|@\w+)|"
            r"(?:whatsapp|telegram|dm|agent|broker|@\w+)[^.!?\n]{0,60}(?:aadhaar\s+(?:photo|copy|front)|bank\s+passbook|debit\s+card\s+photo)|"
            r"వాట్సాప్[^.!?\n]{0,50}(?:ఆధార్\s*ఫోటో|పాస్‌బుక్)|టెలిగ్రామ్\s*ఏజెంట్|"
            r"(?:व्हाट्स\s*[एऐ]प|टेलीग्राम|एजेंट|नोडल\s*अधिकारी)[^.!?\n।]{0,65}(?:आधार\s*(?:फोटो|कॉपी)|बैंक\s*पासबुक|पासबुक\s*फोटो|पैन\s*कार्ड|डेबिट\s*कार्ड|ओटीपी)|"
            r"(?:आधार\s*(?:फोटो|कॉपी)|बैंक\s*पासबुक|पासबुक\s*फोटो|पैन\s*कार्ड|डेबिट\s*कार्ड|ओटीपी)[^.!?\n।]{0,65}(?:व्हाट्स\s*[एऐ]प\s*(?:करें|पर)|टेलीग्राम\s*(?:करें|पर)|एजेंट\s*को))"
        ),
        reason="Asks applicants to send Aadhaar, PAN, passbook, or card details to an unofficial WhatsApp/Telegram agent or DM.",
    ),
    _PhraseRule(
        code="unofficial_phone_scam",
        category="Unofficial Mobile Contact Lure",
        severity=IndicatorSeverity.CRITICAL,
        negation_aware=True,
        pattern=re.compile(
            r"(?i)(?:\b(?:call|contact|whatsapp|sms|dial|message)\s+(?:our\s+)?(?:(?:agent|broker|desk|helper|officer)\s+)?(?:on|at)?\s*[:\-]?\s*(?:\+?91[\s-]?)?[6-9]\d{4}[\s-]?\d{5}\b|"
            r"(?:\+?91[\s-]?)?[6-9]\d{4}[\s-]?\d{5}\s*(?:on\s+)?(?:whatsapp|telegram)\b[^.!?\n]{0,40}\b(?:claim|bonus|approval|kyc|register|money)\b|"
            r"(?:कॉल|संपर्क|व्हाट्स\s*[एऐ]प)\s*(?:करें)?\s*[:\-]?\s*(?:\+?91[\s-]?)?[6-9]\d{4}[\s-]?\d{5}|"
            r"(?:सरकारी\s*)?(?:नोडल\s*)?(?:अधिकारी|एजेंट|हेल्पडेस्क)[^.!?\n।]{0,20}(?:\+?91[\s-]?)?[6-9]\d{4}[\s-]?\d{5}[^.!?\n।]{0,60}(?:व्हाट्स\s*[एऐ]प|कॉल|संपर्क|ओटीपी|पासबुक|शुल्क|फीस|पैसे|भेजें))"
        ),
        reason="Directs citizens to contact an unverified private 10-digit mobile number via call/WhatsApp to claim welfare benefits; official portals and toll-free 1800/1930/155261 helplines must be used instead.",
    ),
    _PhraseRule(
        code="artificial_urgency",
        category="Urgency / Pressure Tactic",
        severity=IndicatorSeverity.WARNING,
        pattern=re.compile(
            r"(?i)(?:\b(?:last\s+(?:date|day|chance)\s+(?:is\s+)?today|apply\s+(?:before\s+midnight|before\s+tonight)|"
            r"(?:expires?|closes?|shuts?)\s+(?:permanently\s+)?(?:in\s+\d+\s+hours?|tonight|today)|"
            r"(?:before|by)\s+tonight|only\s+today|urgent\s+last\s+chance|final\s+notice\s+today|"
            r"(?:window|portal)\s+(?:shuts?|closes?)\s+(?:permanently\s+)?(?:tonight|today)|"
            r"(?:account|beneficiary|subsidy|name)\s+will\s+be\s+(?:blocked|suspended|deactivated|removed|deleted)|"
            r"removed\s+from\s+(?:the\s+)?(?:list|beneficiary\s+list))\b|"
            r"ఈరోజే\s*(?:చివరి|ఆఖరి)\s*(?:తేదీ|రోజు)|నేడే\s*(?:చివరి|ఆఖరి)\s*(?:తేదీ|రోజు)|వెంటనే\s*దరఖాస్తు\s*చేయండి|"
            r"జాబితా\s*నుండి\s*తీసివేస్తారు|వెంటనే\s*అప్‌డేట్\s*చేయకపోతే|"
            r"आज\s*(?:ही\s*)?अंतिम\s*(?:तिथि|तारीख|दिन)|आखिरी\s*मौका|आज\s*रात\s*(?:से\s*पहले|तक)|तुरंत\s*आवेदन\s*करें|"
            r"(?:खाता|नाम|लाभ)\s*(?:बंद|ब्लॉक|रद्द|हटा)\s*(?:हो\s*जाएगा|कर\s*दिया\s*जाएगा))"
        ),
        reason="Uses urgent deadline or fear pressure ('today only', 'before tonight', 'removed from list') commonly seen in misleading or scam forwards.",
    ),
    _PhraseRule(
        code="universal_or_no_docs_claim",
        category="Exaggerated Eligibility Claim",
        severity=IndicatorSeverity.WARNING,
        pattern=re.compile(
            r"(?i)(?:\b(?:everyone(?:\s+in\s+[a-z\s]+)?|all\s+citizens|every\s+indian(?:\s+adult)?)\s+(?:is\s+eligible|will\s+get|can\s+(?:get|enroll)|qualifies)\b|"
            r"\b(?:regardless\s+of\s+(?:family\s+)?income|excludes?\s+nobody|covered\s+under[^.!?\n]{0,45}without\s+conditions?)\b|"
            r"\b(?:no\s+(?:documents?|aadhaar(?:\s+or\s+bank(?:\s+account)?\s+seeding)?|bank\s+(?:account\s+)?seeding|75%\s+attendance|attendance|caste(?:/income)?\s+verification|income\s+(?:limit|check|certificate)|land(?:\s+records?)?)\s+(?:required|needed|checks?|anymore))\b|"
            r"\bno\s+longer\s+(?:requires?|needs?)\s+(?:any\s+)?(?:e-?kyc|ekyc|aadhaar|bank\s+(?:account\s+)?seeding|75%\s+attendance|attendance|caste(?:/income)?\s+verification|income\s+verification|land\s+records?|documents?)\b|"
            r"\bwithout\s+(?:any\s+)?(?:e-?kyc|ekyc|aadhaar|land\s+records?|farmland|landholding|college\s+attendance|attendance\s+checks?|caste(?:/income)?\s+verification|income\s+verification|conditions?)\b|"
            r"\b(?:do\s+not|don't|dont)\s+need\s+(?:bank\s+)?aadhaar(?:\s+seeding)?\b|"
            r"\b(?:removes?\s+landholding\s+limit|urban\s+apartment\s+owners\s+without\s+farmland|cash\s+vouchers?\s+(?:are\s+)?issued\s+at\s+post\s+offices?)\b|"
            r"\b(?:bypass|skip)\s+(?:aadhaar\s+)?(?:e-?kyc|ekyc|biometric)\b|\bplain\s+paper\s+declaration\b|"
            r"అందరికీ\s*(?:వస్తుంది|అర్హత)|ఎలాంటి\s*పత్రాలు\s*అవసరం\s*లేదు|"
            r"e-?KYC\s*లేకపోయినా|భూమి\s*లేకపోయినా|పోస్టాఫీసులో\s*నేరుగా\s*డబ్బులు|"
            r"सभी\s*(?:नागरिकों|लोगों|भारतीयों)\s*को\s*(?:मिलेगा|पात्र)|"
            r"बिना\s*(?:किसी\s*)?(?:दस्तावेज़|दस्तावेज|कागज़|ई-?केवाईसी|आधार|जमीन|भूमि)\s*के|"
            r"कोई\s*(?:दस्तावेज़|दस्तावेज|कागज़)\s*(?:नहीं\s*चाहिए|आवश्यक\s*नहीं))"
        ),
        reason="Claims universal eligibility, waives farmland/income/attendance conditions, or states that mandatory documents/e-KYC can be bypassed.",
    ),
    _PhraseRule(
        code="false_exclusion_override",
        category="Misleading Exclusion Override",
        severity=IndicatorSeverity.WARNING,
        pattern=re.compile(
            r"(?i)(?:\b(?:self-?declaration|self-?certified|override[s]?)\b[^.!?\n]{0,60}(?:tax\s*payer|income\s*tax|exclusion|ineligible|constitutional)|"
            r"\b(?:allows?\s+income\s+tax\s+payers?\s+to\s+qualify|tax\s*payers?\s+(?:can|may)\s+(?:now\s+)?(?:qualify|apply|receive)|self-?declaration\s+(?:waives?|bypasses?|overrides?))\b|"
            r"\b(?:income\s+tax\s+payers?|doctors\s+and\s+engineers(?:\s+paying\s+income\s+tax)?|government\s+officers?|class-?i\s+officers?|institutional\s+trusts?|private\s+companies)\b[^.!?\n]{0,50}\b(?:(?:newly\s+)?allowed|can\s+(?:still\s+)?(?:claim|register|apply)|qualify\s+for)\b|"
            r"సెల్ఫ్\s*డిక్లరేషన్[^.!?\n]{0,40}(?:డబ్బులు|అర్హత)|"
            r"(?:आयकरदाता|सरकारी\s*कर्मचारी)[^.!?\n।]{0,45}(?:भी\s*आवेदन|पात्र\s*हैं|लाभ\s*ले\s*सकते)|स्व-?घोषणा\s*से\s*(?:छूट|मंजूरी))"
        ),
        reason="Claims statutorily excluded categories (such as taxpayers, institutional trusts, or officers) qualify or can bypass exclusions.",
    ),
    _PhraseRule(
        code="official_impersonation_claim",
        category="Government Impersonation Red Flag",
        severity=IndicatorSeverity.CRITICAL,
        negation_aware=True,
        pattern=re.compile(
            r"(?i)(?:\b(?:calling|messaging|writing)\s+from\s+(?:the\s+)?(?:ministry|government|pmo|nodal)\s+(?:approval|verification|relief|disbursal)\s+desk\b|"
            r"\b(?:government|ministry|pmo|collector|dm)\s+(?:approval|verification|nodal)\s+officer\s+on\s+(?:whatsapp|telegram)\b|"
            r"\b(?:whatsapp|telegram)\s+(?:verification|approval)\s+(?:by|from)\s+(?:dm|collector|ministry|government)\s+office\b|"
            r"\b(?:pmo|ministry)\s+relief\s+fund\s+registration\s+(?:agent|officer|desk)\b|"
            r"ప్రభుత్వ\s*అధికారి\s*వాట్సాప్|"
            r"सरकारी\s*(?:नोडल\s*)?अधिकारी[^.!?\n।]{0,65}(?:व्हाट्स\s*[एऐ]प|टेलीग्राम))"
        ),
        reason="Claims direct approval or verification by a government officer/desk over WhatsApp or Telegram—official agencies do not approve welfare benefits via private chat agents.",
    ),
)


def _redact_numeric_pii(snippet: str) -> str:
    return redact_sensitive_text(snippet)


def _extract_snippet(text: str, start: int, end: int, radius: int = 35) -> str:
    left = max(0, start - radius)
    right = min(len(text), end + radius)
    # Expand to word boundaries and preserve any OTP/PIN/CVV keyword preceding a boundary digit sequence.
    while left > 0 and not text[left - 1].isspace() and (start - left) < radius + 20:
        left -= 1
    while right < len(text) and not text[right].isspace() and (right - end) < radius + 20:
        right += 1
    if re.match(r"^\D{0,10}\d{3,16}\b", text[left:right]):
        left = max(0, left - 20)
        while left > 0 and not text[left - 1].isspace() and (start - left) < radius + 40:
            left -= 1
    raw = " ".join(text[left:right].split())
    redacted = _redact_numeric_pii(raw)
    prefix = "..." if left > 0 else ""
    suffix = "..." if right < len(text) else ""
    return f"{prefix}{redacted}{suffix}"


_INLINE_NEGATION_RE = re.compile(
    r"(?i)(?:(?<!\S)(?:न|मत)\s+(?:भेजें|बताएं|साझा\s*करें|दर्ज\s*करें|शेयर\s*करें|डालें|डालो|लिखें|व्हाट्स\s*[एऐ]प\s*करें|दें)|"
    r"व्हाट्स\s*[एऐ]प\s*(?:न|मत)\s*करें|"
    r"\b(?:mat\s+(?:share|bhejo|do|karo|dalo|bharo)|share\s+cheyakandi|pay\s+cheyakandi|ivvakandi|pampakandi)\b)"
)


def _has_advisory_negation(text: str, start: int, end: int) -> bool:
    """Return True when a phrase appears inside a genuine anti-scam/safety negation clause."""
    if _INLINE_NEGATION_RE.search(text[start:end]):
        return True

    pre_window = text[max(0, start - 95) : start]
    # Limit to the active sentence / adversative clause preceding the match.
    clause_breaks = list(_CLAUSE_SPLIT_RE.finditer(pre_window))
    if clause_breaks:
        pre_window = pre_window[clause_breaks[-1].end() :]
    adv_breaks = list(_ADVERSATIVE_SPLIT_RE.finditer(pre_window))
    if adv_breaks:
        pre_window = pre_window[adv_breaks[-1].end() :]

    if _PRE_URGENCY_CTA_RE.search(pre_window):
        return False

    post_window = text[end : min(len(text), end + 85)]
    post_break = _CLAUSE_SPLIT_RE.search(post_window)
    if post_break:
        post_window = post_window[: post_break.start()]

    return bool(_PRE_NEGATION_RE.search(pre_window) or _POST_NEGATION_RE.search(post_window))


_FEE_CLAUSE_SCAM_RE = re.compile(
    r"(?i)(?:\b(?:upi|gpay|google\s*pay|phonepe|paytm|qr|whatsapp|telegram|agent|broker|"
    r"registration|processing|application|service\s+tax|gst|hidden|token|activation|clearance|portal\s+fee)\b|"
    r"రిజిస్ట్రేషన్|ప్రాసెసింగ్|पंजीकरण|प्रोसेसिंग)"
)
_LEGIT_CHARGE_CLAUSE_RE = re.compile(
    r"(?i)(?:\b(?:premium|auto-?debit|bank\s+account|post\s+office|annual(?:ly)?|yearly|deposit|renewal)\b|"
    r"ప్రీమియం|ఆటో-?డెబిట్|प्रीमियम)"
)


def _is_verified_official_charge_match(
    text: str,
    match: re.Match[str],
    matched_schemes: Sequence[GroundedSchemeContext],
) -> bool:
    """Suppress fee scam flag only when a fee mention matches a verified official scheme charge."""
    if not matched_schemes:
        return False
    left = max(0, match.start() - 65)
    right = min(len(text), match.end() + 65)
    left_slice = text[left : match.start()]
    breaks = list(_CLAUSE_SPLIT_RE.finditer(left_slice))
    if breaks:
        left += breaks[-1].end()
    right_slice = text[match.end() : right]
    r_break = _CLAUSE_SPLIT_RE.search(right_slice)
    if r_break:
        right = match.end() + r_break.start()
    clause = text[left:right]

    if _FEE_CLAUSE_SCAM_RE.search(clause) or not _LEGIT_CHARGE_CLAUSE_RE.search(clause):
        return False

    amounts = extract_currency_mentions(match.group(0))
    if not amounts:
        return False

    allowed_charges: set[int] = set()
    for ctx in matched_schemes:
        allowed_charges.update(get_verified_official_charges(ctx).keys())
    if not allowed_charges:
        return False

    return all(item.amount_inr in allowed_charges for item in amounts)


def analyze_phrases(
    text: str,
    matched_schemes: Sequence[GroundedSchemeContext] = (),
) -> tuple[SuspiciousPhraseFinding, ...]:
    """Detect and explain negation-aware suspicious scam or misleading phrases in EN and TE."""
    findings: list[SuspiciousPhraseFinding] = []
    seen_codes: set[str] = set()

    for rule in _PHRASE_RULES:
        if rule.code in seen_codes:
            continue
        for match in rule.pattern.finditer(text):
            if rule.negation_aware and _has_advisory_negation(text, match.start(), match.end()):
                continue
            if rule.code == "fee_or_upi_demand" and _is_verified_official_charge_match(
                text, match, matched_schemes
            ):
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
            break

    return tuple(findings)
