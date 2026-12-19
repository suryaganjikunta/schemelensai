"""Database-backed claim extraction and cross-checking for forwarded messages (Phase 2)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

from app.ai.types import GroundedRule, GroundedSchemeContext
from app.verification.enums import ClaimCheckStatus
from app.verification.types import ClaimComparisonFinding

AmountRole = Literal["BENEFIT", "THRESHOLD", "PREMIUM", "FEE"]
FrequencyTag = Literal["DAILY", "MONTHLY", "QUARTERLY", "FOUR_MONTHLY", "YEARLY", "ONE_TIME"]

# Multiplier keywords across English, Telugu, and Hindi.
_SCALE_MULTIPLIERS: dict[str, int] = {
    "k": 1_000,
    "thousand": 1_000,
    "thousands": 1_000,
    "వేలు": 1_000,
    "వేల": 1_000,
    "हजार": 1_000,
    "हज़ार": 1_000,
    "l": 100_000,
    "lac": 100_000,
    "lacs": 100_000,
    "lakh": 100_000,
    "lakhs": 100_000,
    "లక్ష": 100_000,
    "లక్షలు": 100_000,
    "లక్షల": 100_000,
    "लाख": 100_000,
    "लाखों": 100_000,
    "cr": 10_000_000,
    "crore": 10_000_000,
    "crores": 10_000_000,
    "కోటి": 10_000_000,
    "కోట్లు": 10_000_000,
    "కోట్ల": 10_000_000,
    "करोड़": 10_000_000,
    "करोड": 10_000_000,
}

_UNIT_TOKEN_PATTERN = (
    r"crores?|cr\.?|lakhs?|lacs?|thousands?|"
    r"l(?=$|[\s.,;:!?)}\]/–-])|k(?=$|[\s.,;:!?)}\]/–-])|"
    r"కోట్లు|కోట్ల|కోటి|లక్షలు|లక్షల|లక్ష|వేలు|వేల|"
    r"करोड़|करोड|लाखों|लाख|हज़ार|हजार"
)

# 1. Currency prefix: ₹2 lakh, Rs. 10k, INR 2,00,000, ₹5 crore, రూ. 6,000, रु. 2 लाख
_PREFIX_CURRENCY_RE = re.compile(
    rf"(?i)(?:₹|rs\.?|inr|రూ\.?|रु\.?)\s*(\d[\d,]*(?:\.\d{{1,2}})?)(?:\s*({_UNIT_TOKEN_PATTERN}))?"
)

# 2. Currency suffix: 2 lakh rupees, 10k rs, 5 crore INR, 2 లక్షల రూపాయలు, 2 लाख रुपये
_SUFFIX_CURRENCY_RE = re.compile(
    rf"(?i)(?<![₹\d,])\b(\d[\d,]*(?:\.\d{{1,2}})?)(?:\s*({_UNIT_TOKEN_PATTERN}))?\s*"
    r"(?:rupees?|rs\.?|inr|రూపాయలు|రూపాయల|रुपये|रुपए)(?=$|[\s.,;:!?)}\]/–-])"
)

# 3. Bare scaled monetary phrases preceded by an explicit financial cue (avoids matching "10 lakh farmers").
_CUED_UNIT_AMOUNT_RE = re.compile(
    r"(?i)\b(?:benefit|cover|coverage|loan|credit|pension|income|limit|ceiling|subsidy|deposit|"
    r"assistance|insurance|payout|bonus|worth|up\s+to|upto|not\s+exceed|exceeding)\s+(?:of\s+)?"
    r"(\d[\d,]*(?:\.\d{1,2})?)\s*"
    r"(crores?|cr\.?|lakhs?|lacs?|thousands?|k(?=$|[\s.,;:!?)}\]/–-])|"
    r"కోట్లు|కోట్ల|కోటి|లక్షలు|లక్షల|లక్ష|వేలు|వేల|करोड़|करोड|लाख|हज़ार|हजार)"
    r"(?!\s+(?:farmers?|beneficiaries|students?|people|families|households?|citizens?|women|"
    r"applicants?|members?|accounts?|units?|days?|installments?|రైతులు|విద్యార్థులు|కుటుంబాలు|किसान|लोग|परिवार))"
)

_RANGE_CONNECTOR_RE = re.compile(r"^\s*(?:[-–—]|to|నుండి|से)\s*$", re.IGNORECASE)
_CLAUSE_BREAK_RE = re.compile(r"[.!?\n;:]")

# Role classification regexes (evaluated on local sentence/clause around an amount).
_LEGIT_PREMIUM_CUE_RE = re.compile(
    r"(?i)(?:\b(?:annual\s+premium|yearly\s+premium|premium|auto-?debit|annual\s+contribution|deposits?)\b|"
    r"(?:₹|rs\.?|inr)\s*\d[\d,]*(?:\s*/\s*(?:year|yr|annum)|\s+annual|\s+per\s+year)|"
    r"ప్రీమియం|ఆటో-?డెబిట్|प्रीमियम)"
)
_BENEFIT_BOUNDARY_RE = re.compile(
    r"(?i)(?:\b(?:for|towards|offering|providing|gives?)\b|ప్రీమియంతో|ప్రీమియం\s*పై|प्रीमियम\s*(?:के\s*साथ|पर))"
)
_BENEFIT_COVER_RIGHT_RE = re.compile(
    r"(?i)(?:\b(?:life\s+(?:insurance\s+)?cover(?:age)?|accident(?:al)?\s+(?:insurance\s+)?cover(?:age)?|"
    r"insurance\s+cover(?:age)?|health\s+cover(?:age)?|sum\s+assured|coverage)\b|"
    r"జీవిత\s*బీమా|బీమా\s*కవర్|ప్రమాద\s*బీమా|జీవన\s*బీమా|"
    r"जीवन\s*बीमा|बीमा\s*कवर|दुर्घटना\s*बीमा|स्वास्थ्य\s*बीमा)"
)
_SCAM_CHANNEL_CUE_RE = re.compile(
    r"(?i)(?:\b(?:upi|gpay|google\s*pay|phonepe|paytm|qr\s*code|whatsapp|telegram|agent|broker|"
    r"registration\s+fee|processing\s+(?:fee|charge)|application\s+(?:fee|charge)|"
    r"service\s+tax|convenience\s+fee|hidden\s+(?:fee|charge)|token\s+(?:fee|deposit)|"
    r"activation\s+(?:fee|charge)|clearance\s+(?:fee|charge))\b|"
    r"రిజిస్ట్రేషన్\s*ఫీజు|ప్రాసెసింగ్\s*ఫీజు|पंजीकरण\s*शुल्क|प्रोसेसिंग\s*(?:फीस|शुल्क))"
)
_FEE_CONTEXT_RE = re.compile(
    r"(?i)(?:\b(?<!tuition\s)(?<!examination\s)(?<!exam\s)(?<!special\s)(?<!college\s)(?<!hostel\s)"
    r"(?:registration|processing|application|verification|kyc|e-?kyc|activation|clearance|portal|"
    r"file|service|convenience|handling|hidden|token|refundable|agent)?\s*"
    r"(?:fee|fees|charge|charges|cost|tax)\b|"
    r"\b(?:pay|payment|send|transfer)\s+(?:₹|rs\.?|inr)|"
    r"ఫీజు|శుల్కం|ఛార్జ్|शुल्क|फीस)"
)
_THRESHOLD_CONTEXT_RE = re.compile(
    r"(?i)(?:\b(?:retired\s+pensioners?|superannuated|pensioners?\s+drawing|drawing\s+(?:a\s+)?(?:monthly\s+)?pension|"
    r"income\s+(?:limit|cap|ceiling|criteria|threshold|below|above|under|exceed|not\s+exceed)|"
    r"(?:annual|monthly|total)\s+(?:family\s+|household\s+)?income|family\s+income|household\s+income|"
    r"earning\s+(?:more|less|above|below)|salary\s+(?:above|below|exceed)|"
    r"ineligible|excluded|exclusion\s+(?:norm|rule|criteria|threshold)|must\s+not\s+exceed|credit\s+requirement)\b|"
    r"మాసిక\s*పెన్షన్|కుటుంబ\s*ఆదాయం|ఆదాయ\s*పరిమితి|वार्षिक\s*आय|आय\s*सीमा|मासिक\s*पेंशन\s*पाने)"
)

# Frequency extraction patterns.
_FREQ_PATTERNS: tuple[tuple[FrequencyTag, re.Pattern[str]], ...] = (
    (
        "FOUR_MONTHLY",
        re.compile(
            r"(?i)(?:\bevery\s+(?:four|4)\s+months?\b|\bfour-?monthly\b|"
            r"\b(?:three|3)\s+(?:equal\s+)?installments?\s+(?:per\s+year|a\s+year|annually)\b|"
            r"నాలుగు\s*నెలలకు|మూడు\s*(?:సమాన\s*)?వాయిదా|चार\s*महीने)"
        ),
    ),
    (
        "QUARTERLY",
        re.compile(r"(?i)(?:\bquarterly\b|\bper\s+quarter\b|\bevery\s+(?:three|3)\s+months?\b|త్రైమాసిక|तिमाही)"),
    ),
    (
        "MONTHLY",
        re.compile(
            r"(?i)(?:\b(?:per|every|each)\s+month\b|/\s*mo(?:nth)?\b|\bmonthly\b|"
            r"నెలకు|ప్రతి\s*నెల|నెలవారీ|प्रति\s*माह|हर\s*महीने|मासिक)"
        ),
    ),
    (
        "YEARLY",
        re.compile(
            r"(?i)(?:\b(?:per|every|each)\s+(?:financial\s+)?year\b|/\s*(?:yr|year|annum)\b|"
            r"\bper\s+annum\b|\bannual(?:ly)?\b|\byearly\b|"
            r"సంవత్సరానికి|ఏడాదికి|వార్షిక|प्रति\s*वर्ष|सालाना|हर\s*साल|वार्षिक)"
        ),
    ),
    (
        "DAILY",
        re.compile(r"(?i)(?:\b(?:per|every|each)\s+day\b|/\s*day\b|\bdaily\b|రోజుకు|प्रति\s*दिन|दैनिक)"),
    ),
    (
        "ONE_TIME",
        re.compile(
            r"(?i)(?:\bone-?time\b|\blump\s*-?\s*sum\b|\bsingle\s+(?:payout|bonus|payment|grant)\b|"
            r"ఒకేసారి|एकमुश्त)"
        ),
    ),
)
_NON_CURRENCY_ELECTRICITY_MONTHLY_RE = re.compile(
    r"(?i)\bunits?\s+(?:of\s+)?(?:free\s+)?electricity\s+per\s+month\b"
)

# Recipient scope patterns (per-family/household vs per-individual/both spouses).
_PER_FAMILY_CUE_RE = re.compile(
    r"(?i)(?:\b(?:per\s+(?:rural\s+|eligible\s+)?(?:family|household)|farmer\s+famil(?:y|ies)|"
    r"husband,\s*wife,\s*and\s*minor\s*children|residential\s+households?|per\s+household\s+unit)\b|"
    r"కుటుంబానికి|ప్రతి\s*కుటుంబానికి|प्रति\s*परिवार)"
)
_PER_INDIVIDUAL_CLAIM_RE = re.compile(
    r"(?i)(?:\b(?:both\s+spouses?(?:\s+registered\s+separately)?(?:\s+can\s+each)?|"
    r"each\s+(?:spouse|family\s+member|adult\s+member)\s+(?:gets?|receives?|can\s+(?:collect|claim))|"
    r"every\s+(?:family\s+)?member\s+(?:gets?|receives?|can\s+(?:collect|claim))|"
    r"per\s+(?:person|individual)\s+(?:in\s+the\s+family|separately))\b|"
    r"భార్యాభర్తలు\s*ఇద్దరూ\s*విడిగా|కుటుంబంలోని\s*ప్రతి\s*ఒక్కరికి|परिवार\s*के\s*हर\s*सदस्य\s*को)"
)

_NO_DOCS_OR_EKYC_RE = re.compile(
    r"(?i)\b(?:no\s+documents?\s+(?:required|needed)|without\s+(?:any\s+)?(?:e-?kyc|ekyc|aadhaar|land\s+records?)|no\s+land\s+required)\b|"
    r"ఎలాంటి\s*పత్రాలు\s*అవసరం\s*లేదు|e-?KYC\s*లేకపోయినా|कोई\s*दस्तावेज़\s*नहीं"
)
_UNIVERSAL_ELIGIBILITY_RE = re.compile(
    r"(?i)\b(?:everyone|all\s+citizens|every\s+indian)\s+(?:is\s+eligible|will\s+get|can\s+get)\b|"
    r"అందరికీ\s*(?:వస్తుంది|అర్హత)|सभी\s*नागरिकों\s*को"
)
_NO_AGE_LIMIT_RE = re.compile(
    r"(?i)(?:\b(?:no\s+age\s+limit|any\s+age\s+(?:can\s+(?:join|apply|enroll)|is\s+eligible)|"
    r"all\s+ages?\s+(?:are\s+)?eligible|without\s+(?:any\s+)?age\s+limit)\b|"
    r"వయస్సు\s*పరిమితి\s*లేదు|कोई\s*आयु\s*सीमा\s*नहीं)"
)
_ENROLL_AGE_RANGE_RE = re.compile(
    r"(?i)\b(?:join(?:ing)?|enroll(?:ment)?|apply|open|eligible)\b[^.!?\n]{0,30}"
    r"(?:(?:ages?\s*(?:between\s*)?)?(\d{1,2})\s*(?:to|[-–])\s*(\d{1,2})\s*(?:years?)?|"
    r"up\s+to\s+age\s+(\d{1,2})\b|at\s+age\s+(\d{1,2})\b)"
)
_PAYOUT_AGE_CONTEXT_RE = re.compile(
    r"(?i)\b(?:pension|retire|withdrawal|continues|cover|maturity|after|starting)\s+(?:at|after|up\s+to)\s+age\s*$"
)
_RULE_AGE_BETWEEN_RE = re.compile(r"(?i)\bbetween\s+(\d{1,2})\s+and\s+(\d{1,2})\s+years?\b")
_RULE_AGE_BELOW_RE = re.compile(r"(?i)\bbelow\s+(\d{1,2})\s+years?\b")
_RULE_AGE_MIN_RE = re.compile(r"(?i)\b(?:at\s+least|minimum\s+age[^0-9]{0,20}|attained|begins\s+at)\s+(\d{1,2})\s+years?\b")
_OUT_OF_STATE_CLAIM_RE = re.compile(
    r"(?i)(?:\b(?:any\s+state\s+(?:resident|citizen|student)|all\s+(?:over\s+india|indian\s+states)|"
    r"out-?of-?state\s+(?:students?|residents?|farmers?|families)|non-?ap\s+residents?)\b[^.!?\n]{0,40}"
    r"\b(?:eligible|qualify|covered|can\s+apply|can\s+claim)\b)"
)
_DAYS_WORK_RE = re.compile(
    r"(?i)\b(\d{1,3})\s+days?\s+(?:of\s+)?(?:guaranteed\s+|unskilled\s+|wage\s+){0,2}(?:work|employment)\b"
)


@dataclass(frozen=True)
class CurrencyMention:
    amount_inr: int
    raw_label: str
    start: int
    end: int
    raw_num: float
    multiplier: int


def _parse_multiplier(unit_token: str | None) -> int:
    if not unit_token:
        return 1
    normalized = unit_token.strip().rstrip(".").lower()
    return _SCALE_MULTIPLIERS.get(normalized, 1)


def _clause_around(text: str, start: int, end: int, radius: int = 65) -> str:
    left_bound = max(0, start - radius)
    right_bound = min(len(text), end + radius)
    left_slice = text[left_bound:start]
    breaks_left = list(_CLAUSE_BREAK_RE.finditer(left_slice))
    if breaks_left:
        left_bound += breaks_left[-1].end()
    right_slice = text[end:right_bound]
    break_right = _CLAUSE_BREAK_RE.search(right_slice)
    if break_right:
        right_bound = end + break_right.start()
    return text[left_bound:right_bound]


def extract_currency_mentions(text: str) -> list[CurrencyMention]:
    """Extract normalized Indian/English/Telugu/Hindi currency amounts with range unit propagation."""
    raw_matches: list[CurrencyMention] = []

    def _add_match(start: int, end: int, num_str: str, unit_str: str | None, raw_text: str) -> None:
        for existing in raw_matches:
            if not (end <= existing.start or start >= existing.end):
                return
        cleaned_num = num_str.replace(",", "")
        try:
            num_val = float(cleaned_num)
        except ValueError:
            return
        mult = _parse_multiplier(unit_str)
        amount = int(round(num_val * mult))
        if amount <= 0:
            return
        raw_matches.append(
            CurrencyMention(
                amount_inr=amount,
                raw_label=" ".join(raw_text.split()),
                start=start,
                end=end,
                raw_num=num_val,
                multiplier=mult,
            )
        )

    for match in _PREFIX_CURRENCY_RE.finditer(text):
        _add_match(match.start(), match.end(), match.group(1), match.group(2), match.group(0))

    for match in _SUFFIX_CURRENCY_RE.finditer(text):
        _add_match(match.start(), match.end(), match.group(1), match.group(2), match.group(0))

    for match in _CUED_UNIT_AMOUNT_RE.finditer(text):
        num_start = match.start(1)
        _add_match(num_start, match.end(), match.group(1), match.group(2), text[num_start : match.end()])

    raw_matches.sort(key=lambda item: item.start)

    # Propagate trailing unit across range connectors: e.g., "₹5–₹10 lakh" -> 500,000 & 1,000,000.
    resolved = list(raw_matches)
    for idx in range(len(resolved) - 2, -1, -1):
        curr = resolved[idx]
        nxt = resolved[idx + 1]
        if curr.multiplier == 1 and nxt.multiplier > 1 and curr.raw_num < 1000:
            gap = text[curr.end : nxt.start]
            if _RANGE_CONNECTOR_RE.match(gap):
                resolved[idx] = CurrencyMention(
                    amount_inr=int(round(curr.raw_num * nxt.multiplier)),
                    raw_label=curr.raw_label,
                    start=curr.start,
                    end=curr.end,
                    raw_num=curr.raw_num,
                    multiplier=nxt.multiplier,
                )

    return resolved


def _immediate_charge_window(text: str, start: int, end: int) -> str:
    """Return a tight local window around an amount to distinguish premiums/deposits from benefit cover."""
    left_bound = max(0, start - 32)
    left_slice = text[left_bound:start]
    breaks_left = list(re.finditer(r"[,.;:!?\(\)]", left_slice))
    if breaks_left:
        left_bound += breaks_left[-1].end()
        left_slice = text[left_bound:start]
    benefit_breaks = list(_BENEFIT_BOUNDARY_RE.finditer(left_slice))
    if benefit_breaks:
        left_bound += benefit_breaks[-1].end()

    right_bound = min(len(text), end + 32)
    right_slice = text[end:right_bound]
    r_break = re.search(r"[,.;:!?\(\)]|\b(?:for|towards)\b", right_slice, re.IGNORECASE)
    if r_break:
        right_bound = end + r_break.start()

    return text[left_bound:right_bound]


def _classify_mention_role(text: str, mention: CurrencyMention) -> AmountRole:
    clause = _clause_around(text, mention.start, mention.end)
    if _SCAM_CHANNEL_CUE_RE.search(clause):
        return "FEE"
    right_immediate = text[mention.end : min(len(text), mention.end + 35)]
    if _BENEFIT_COVER_RIGHT_RE.search(right_immediate):
        return "BENEFIT"
    charge_window = _immediate_charge_window(text, mention.start, mention.end)
    if _LEGIT_PREMIUM_CUE_RE.search(charge_window):
        return "PREMIUM"
    if _THRESHOLD_CONTEXT_RE.search(clause):
        return "THRESHOLD"
    short_window = _clause_around(text, mention.start, mention.end, radius=30)
    if _FEE_CONTEXT_RE.search(short_window):
        return "FEE"
    return "BENEFIT"


def get_verified_official_charges(ctx: GroundedSchemeContext) -> dict[int, str]:
    """Return official premium/deposit amounts documented in VERIFIED scheme records."""
    charges: dict[int, str] = {}
    if ctx.verification_status != "VERIFIED":
        return charges

    texts = [ctx.benefit_summary_en or "", ctx.short_description_en]
    texts.extend(rule.description_en for rule in ctx.verified_rules)
    for text in texts:
        if not text:
            continue
        for mention in extract_currency_mentions(text):
            charge_window = _immediate_charge_window(text, mention.start, mention.end)
            if _LEGIT_PREMIUM_CUE_RE.search(charge_window):
                label = (
                    "official annual premium"
                    if "premium" in charge_window.lower() or "auto-debit" in charge_window.lower()
                    else "official scheme deposit"
                )
                charges.setdefault(mention.amount_inr, label)
    return charges


def _extract_scheme_amount_sets(
    ctx: GroundedSchemeContext,
) -> tuple[set[int], dict[int, str], dict[int, GroundedRule], dict[int, GroundedRule]]:
    """Derive verified benefit amounts, official charges, and verified/unverified rule thresholds from DB."""
    benefit_amounts: set[int] = set()
    official_charges = get_verified_official_charges(ctx)

    for text in (ctx.benefit_summary_en or "", ctx.short_description_en):
        if not text:
            continue
        for mention in extract_currency_mentions(text):
            charge_window = _immediate_charge_window(text, mention.start, mention.end)
            if mention.amount_inr in official_charges and _LEGIT_PREMIUM_CUE_RE.search(charge_window):
                continue
            benefit_amounts.add(mention.amount_inr)

    verified_thresholds: dict[int, GroundedRule] = {}
    for rule in ctx.verified_rules:
        for rule_text in (rule.description_en, rule.source_excerpt or ""):
            for mention in extract_currency_mentions(rule_text):
                if mention.amount_inr in official_charges and "premium" in rule_text.lower():
                    continue
                verified_thresholds.setdefault(mention.amount_inr, rule)

    unverified_thresholds: dict[int, GroundedRule] = {}
    for rule in ctx.unverified_rules:
        for rule_text in (rule.description_en, rule.source_excerpt or ""):
            for mention in extract_currency_mentions(rule_text):
                unverified_thresholds.setdefault(mention.amount_inr, rule)

    return benefit_amounts, official_charges, verified_thresholds, unverified_thresholds


def _extract_frequencies(text: str) -> set[FrequencyTag]:
    found: set[FrequencyTag] = set()
    for tag, pattern in _FREQ_PATTERNS:
        if pattern.search(text):
            found.add(tag)
    return found


def _extract_scheme_benefit_frequencies(ctx: GroundedSchemeContext) -> set[FrequencyTag]:
    primary = ctx.benefit_summary_en or ""
    freqs = _extract_frequencies(primary)
    if not freqs:
        cleaned_short = _NON_CURRENCY_ELECTRICITY_MONTHLY_RE.sub("", ctx.short_description_en)
        freqs = _extract_frequencies(cleaned_short)
    return freqs


def _primary_source_key(ctx: GroundedSchemeContext) -> str | None:
    return ctx.sources[0].source_key if ctx.sources else None


def _format_rupee_set(values: set[int]) -> str:
    return ", ".join(f"₹{n:,}" for n in sorted(values))


def _check_frequency_claims(
    message_text: str,
    benefit_mentions: list[CurrencyMention],
    has_threshold_mentions: bool,
    ctx: GroundedSchemeContext,
    source_key: str | None,
) -> list[ClaimComparisonFinding]:
    if ctx.verification_status != "VERIFIED":
        return []

    scheme_freqs = _extract_scheme_benefit_frequencies(ctx)
    benefit_lower = f"{ctx.benefit_summary_en or ''} {ctx.short_description_en}".lower()
    is_insurance_cover = any(
        k in benefit_lower for k in ("life insurance", "accidental death", "accidental insurance", "life cover")
    )

    if not scheme_freqs:
        if any(k in benefit_lower for k in ("subsidy", "loan", "credit", "insurance cover", "e-voucher")):
            scheme_freqs = {"ONE_TIME"}
        else:
            return []

    claimed_freqs: set[FrequencyTag] = set()
    if benefit_mentions:
        for mention in benefit_mentions:
            clause = _clause_around(message_text, mention.start, mention.end, radius=55)
            cleaned_clause = _NON_CURRENCY_ELECTRICITY_MONTHLY_RE.sub("", clause)
            claimed_freqs.update(_extract_frequencies(cleaned_clause))
    elif not has_threshold_mentions and not _THRESHOLD_CONTEXT_RE.search(message_text):
        cleaned_msg = _NON_CURRENCY_ELECTRICITY_MONTHLY_RE.sub("", message_text)
        claimed_freqs.update(_extract_frequencies(cleaned_msg))

    if not claimed_freqs:
        return []

    allowed = set(scheme_freqs)
    if "FOUR_MONTHLY" in allowed:
        allowed.add("YEARLY")
    if is_insurance_cover:
        allowed.update({"YEARLY", "ONE_TIME"})

    contradicted = sorted(tag for tag in claimed_freqs if tag not in allowed)
    if not contradicted:
        return []

    expected_labels = ", ".join(sorted(scheme_freqs))
    claimed_labels = ", ".join(contradicted)
    return [
        ClaimComparisonFinding(
            claim_type="benefit_frequency",
            claimed_text=claimed_labels.lower().replace("_", " "),
            status=ClaimCheckStatus.CONTRADICTED,
            expected_summary=ctx.benefit_summary_en or ctx.short_description_en,
            source_key=source_key,
            reason=(
                f"Message claims '{claimed_labels}' payout frequency, which contradicts verified "
                f"disbursement cadence ({expected_labels}) for {ctx.name_en}."
            ),
        )
    ]


def _check_scope_and_rule_conditions(
    message_text: str,
    ctx: GroundedSchemeContext,
    source_key: str | None,
) -> list[ClaimComparisonFinding]:
    findings: list[ClaimComparisonFinding] = []
    combined_scheme_text = " ".join(
        [
            ctx.benefit_summary_en or "",
            ctx.short_description_en,
            *(r.description_en for r in ctx.verified_rules),
        ]
    )

    # 1. Per-family/household vs per-individual/both-spouses scope contradiction.
    if ctx.verification_status == "VERIFIED" and _PER_FAMILY_CUE_RE.search(combined_scheme_text):
        indiv_match = _PER_INDIVIDUAL_CLAIM_RE.search(message_text)
        if indiv_match:
            findings.append(
                ClaimComparisonFinding(
                    claim_type="benefit_scope",
                    claimed_text=" ".join(indiv_match.group(0).split()),
                    status=ClaimCheckStatus.CONTRADICTED,
                    expected_summary=ctx.benefit_summary_en or ctx.short_description_en,
                    source_key=source_key,
                    reason=(
                        f"Message claims per-individual/separate-spouse payouts, contradicting the "
                        f"per-family/household entitlement scope verified for {ctx.name_en}."
                    ),
                )
            )

    # 2. Verified age-limit rules vs "no age limit" or out-of-range joining age claims.
    age_rules = [r for r in ctx.verified_rules if "age" in r.field_name.lower()]
    if age_rules:
        age_rule = age_rules[0]
        no_age_match = _NO_AGE_LIMIT_RE.search(message_text)
        if no_age_match:
            findings.append(
                ClaimComparisonFinding(
                    claim_type="eligibility_condition",
                    claimed_text=" ".join(no_age_match.group(0).split()),
                    status=ClaimCheckStatus.CONTRADICTED,
                    expected_summary=age_rule.description_en,
                    source_key=age_rule.source_key,
                    reason=(
                        f"Message claims there is no age limit, contradicting verified age criteria "
                        f"for {ctx.name_en}: {age_rule.description_en}"
                    ),
                )
            )
        else:
            rule_min: int | None = None
            rule_max: int | None = None
            m_between = _RULE_AGE_BETWEEN_RE.search(age_rule.description_en)
            m_below = _RULE_AGE_BELOW_RE.search(age_rule.description_en)
            m_min = _RULE_AGE_MIN_RE.search(age_rule.description_en)
            if m_between:
                rule_min, rule_max = int(m_between.group(1)), int(m_between.group(2))
            elif m_below:
                rule_max = int(m_below.group(1)) - 1
            elif m_min:
                rule_min = int(m_min.group(1))

            enroll_match = _ENROLL_AGE_RANGE_RE.search(message_text)
            if enroll_match and (rule_min is not None or rule_max is not None):
                prefix_before_age = message_text[max(0, enroll_match.end() - 32) : enroll_match.end()]
                is_payout_age = bool(_PAYOUT_AGE_CONTEXT_RE.search(re.sub(r"\d+$", "", prefix_before_age)))
                if not is_payout_age:
                    claimed_low = int(enroll_match.group(1)) if enroll_match.group(1) else None
                    claimed_high = int(
                        enroll_match.group(2) or enroll_match.group(3) or enroll_match.group(4)
                    )
                    out_of_bounds = (
                        (rule_max is not None and claimed_high > rule_max)
                        or (rule_min is not None and claimed_low is not None and claimed_low < rule_min)
                    )
                    if out_of_bounds:
                        findings.append(
                            ClaimComparisonFinding(
                                claim_type="eligibility_condition",
                                claimed_text=" ".join(enroll_match.group(0).split()),
                                status=ClaimCheckStatus.CONTRADICTED,
                                expected_summary=age_rule.description_en,
                                source_key=age_rule.source_key,
                                reason=(
                                    f"Claimed enrollment age '{' '.join(enroll_match.group(0).split())}' "
                                    f"conflicts with verified age rule for {ctx.name_en}: {age_rule.description_en}"
                                ),
                            )
                        )

    # 3. Verified state-domicile rules (e.g. AP state schemes) vs out-of-state / all-India claims.
    domicile_rules = [r for r in ctx.verified_rules if r.field_name == "domicile_state"]
    if domicile_rules:
        out_state_match = _OUT_OF_STATE_CLAIM_RE.search(message_text)
        if out_state_match:
            findings.append(
                ClaimComparisonFinding(
                    claim_type="eligibility_condition",
                    claimed_text=" ".join(out_state_match.group(0).split()),
                    status=ClaimCheckStatus.CONTRADICTED,
                    expected_summary=domicile_rules[0].description_en,
                    source_key=domicile_rules[0].source_key,
                    reason=(
                        f"Message claims out-of-state/all-India eligibility, contradicting the verified "
                        f"state domicile requirement for {ctx.name_en}."
                    ),
                )
            )

    # 4. Verified guaranteed employment-days claims (e.g., MGNREGA 100 days/year).
    if ctx.verification_status == "VERIFIED" and ctx.benefit_summary_en:
        known_days = {int(m.group(1)) for m in _DAYS_WORK_RE.finditer(ctx.benefit_summary_en)}
        if known_days:
            for dm in _DAYS_WORK_RE.finditer(message_text):
                claimed_days = int(dm.group(1))
                raw_days = " ".join(dm.group(0).split())
                if claimed_days in known_days:
                    findings.append(
                        ClaimComparisonFinding(
                            claim_type="benefit_entitlement",
                            claimed_text=raw_days,
                            status=ClaimCheckStatus.SUPPORTED,
                            expected_summary=ctx.benefit_summary_en,
                            source_key=source_key,
                            reason=f"Entitlement '{raw_days}' matches verified statutory work guarantee for {ctx.name_en}.",
                        )
                    )
                else:
                    expected_str = ", ".join(f"{d} days" for d in sorted(known_days))
                    findings.append(
                        ClaimComparisonFinding(
                            claim_type="benefit_entitlement",
                            claimed_text=raw_days,
                            status=ClaimCheckStatus.CONTRADICTED,
                            expected_summary=ctx.benefit_summary_en,
                            source_key=source_key,
                            reason=(
                                f"Claimed entitlement '{raw_days}' does not match verified statutory "
                                f"work guarantee ({expected_str}) for {ctx.name_en}."
                            ),
                        )
                    )

    return findings


def analyze_claims(
    message_text: str,
    matched_schemes: tuple[GroundedSchemeContext, ...],
) -> tuple[ClaimComparisonFinding, ...]:
    """Compare currency, unit-scaled amounts, frequencies, thresholds, charges, and rules against DB."""
    if not matched_schemes:
        return ()

    findings: list[ClaimComparisonFinding] = []
    all_mentions = extract_currency_mentions(message_text)

    classified_mentions: list[tuple[CurrencyMention, AmountRole]] = [
        (mention, _classify_mention_role(message_text, mention))
        for mention in all_mentions
    ]
    has_threshold_mentions = any(role == "THRESHOLD" for _, role in classified_mentions)

    for ctx in matched_schemes:
        source_key = _primary_source_key(ctx)
        benefit_amounts, official_charges, verified_thresholds, unverified_thresholds = (
            _extract_scheme_amount_sets(ctx)
        )

        seen_amount_roles: set[tuple[AmountRole, int]] = set()
        benefit_mentions_for_freq: list[CurrencyMention] = []

        for mention, role in classified_mentions:
            key = (role, mention.amount_inr)
            if key in seen_amount_roles:
                continue
            seen_amount_roles.add(key)

            if role == "FEE":
                continue

            if role == "PREMIUM":
                if ctx.verification_status == "VERIFIED" and official_charges:
                    if mention.amount_inr in official_charges:
                        charge_desc = official_charges[mention.amount_inr]
                        findings.append(
                            ClaimComparisonFinding(
                                claim_type="official_charge",
                                claimed_text=mention.raw_label,
                                status=ClaimCheckStatus.SUPPORTED,
                                expected_summary=ctx.benefit_summary_en or ctx.short_description_en,
                                source_key=source_key,
                                reason=(
                                    f"Amount '{mention.raw_label}' (₹{mention.amount_inr:,}) matches "
                                    f"the verified {charge_desc} for {ctx.name_en}."
                                ),
                            )
                        )
                    else:
                        findings.append(
                            ClaimComparisonFinding(
                                claim_type="official_charge",
                                claimed_text=mention.raw_label,
                                status=ClaimCheckStatus.CONTRADICTED,
                                expected_summary=ctx.benefit_summary_en or ctx.short_description_en,
                                source_key=source_key,
                                reason=(
                                    f"Claimed premium/charge '{mention.raw_label}' (₹{mention.amount_inr:,}) "
                                    f"does not match verified official charge ({_format_rupee_set(set(official_charges))}) "
                                    f"for {ctx.name_en}."
                                ),
                            )
                        )
                else:
                    findings.append(
                        ClaimComparisonFinding(
                            claim_type="official_charge",
                            claimed_text=mention.raw_label,
                            status=ClaimCheckStatus.UNVERIFIED,
                            expected_summary=ctx.benefit_summary_en or ctx.short_description_en,
                            source_key=source_key,
                            reason=(
                                f"Scheme '{ctx.name_en}' has no verified official premium/charge matching "
                                f"'{mention.raw_label}'; confirm directly on the official portal."
                            ),
                        )
                    )
                continue

            if role == "THRESHOLD":
                if mention.amount_inr in verified_thresholds:
                    rule = verified_thresholds[mention.amount_inr]
                    findings.append(
                        ClaimComparisonFinding(
                            claim_type="eligibility_threshold",
                            claimed_text=mention.raw_label,
                            status=ClaimCheckStatus.SUPPORTED,
                            expected_summary=rule.description_en,
                            source_key=rule.source_key,
                            reason=(
                                f"Threshold '{mention.raw_label}' (₹{mention.amount_inr:,}) matches "
                                f"verified eligibility/exclusion rule for {ctx.name_en}."
                            ),
                        )
                    )
                elif mention.amount_inr in unverified_thresholds:
                    rule = unverified_thresholds[mention.amount_inr]
                    findings.append(
                        ClaimComparisonFinding(
                            claim_type="eligibility_threshold",
                            claimed_text=mention.raw_label,
                            status=ClaimCheckStatus.UNVERIFIED,
                            expected_summary=rule.description_en,
                            source_key=rule.source_key,
                            reason=(
                                f"Threshold '{mention.raw_label}' corresponds to a rule marked NEEDS_REVIEW "
                                f"for {ctx.name_en} and requires direct Government Order confirmation."
                            ),
                        )
                    )
                elif ctx.verification_status == "VERIFIED" and verified_thresholds:
                    first_rule = next(iter(verified_thresholds.values()))
                    findings.append(
                        ClaimComparisonFinding(
                            claim_type="eligibility_threshold",
                            claimed_text=mention.raw_label,
                            status=ClaimCheckStatus.CONTRADICTED,
                            expected_summary=first_rule.description_en,
                            source_key=first_rule.source_key,
                            reason=(
                                f"Claimed threshold '{mention.raw_label}' (₹{mention.amount_inr:,}) does not "
                                f"match verified threshold ({_format_rupee_set(set(verified_thresholds))}) "
                                f"for {ctx.name_en}."
                            ),
                        )
                    )
                else:
                    findings.append(
                        ClaimComparisonFinding(
                            claim_type="eligibility_threshold",
                            claimed_text=mention.raw_label,
                            status=ClaimCheckStatus.UNVERIFIED,
                            expected_summary=ctx.benefit_summary_en or ctx.short_description_en,
                            source_key=source_key,
                            reason=(
                                f"Eligibility/income threshold '{mention.raw_label}' for {ctx.name_en} "
                                "is not verified in the database and requires direct official confirmation."
                            ),
                        )
                    )
                continue

            # role == "BENEFIT"
            benefit_mentions_for_freq.append(mention)
            if ctx.verification_status == "VERIFIED" and (benefit_amounts or official_charges):
                if mention.amount_inr in benefit_amounts:
                    findings.append(
                        ClaimComparisonFinding(
                            claim_type="benefit_amount",
                            claimed_text=mention.raw_label,
                            status=ClaimCheckStatus.SUPPORTED,
                            expected_summary=ctx.benefit_summary_en or ctx.short_description_en,
                            source_key=source_key,
                            reason=(
                                f"Amount '{mention.raw_label}' (₹{mention.amount_inr:,}) matches "
                                f"verified benefit figures for {ctx.name_en}."
                            ),
                        )
                    )
                elif mention.amount_inr in official_charges:
                    findings.append(
                        ClaimComparisonFinding(
                            claim_type="official_charge",
                            claimed_text=mention.raw_label,
                            status=ClaimCheckStatus.SUPPORTED,
                            expected_summary=ctx.benefit_summary_en or ctx.short_description_en,
                            source_key=source_key,
                            reason=(
                                f"Amount '{mention.raw_label}' (₹{mention.amount_inr:,}) matches "
                                f"verified {official_charges[mention.amount_inr]} for {ctx.name_en}."
                            ),
                        )
                    )
                else:
                    findings.append(
                        ClaimComparisonFinding(
                            claim_type="benefit_amount",
                            claimed_text=mention.raw_label,
                            status=ClaimCheckStatus.CONTRADICTED,
                            expected_summary=ctx.benefit_summary_en or ctx.short_description_en,
                            source_key=source_key,
                            reason=(
                                f"Claimed amount '{mention.raw_label}' (₹{mention.amount_inr:,}) does not match "
                                f"verified DB benefit figures ({_format_rupee_set(benefit_amounts)}) for {ctx.name_en}."
                            ),
                        )
                    )
            else:
                findings.append(
                    ClaimComparisonFinding(
                        claim_type="benefit_amount",
                        claimed_text=mention.raw_label,
                        status=ClaimCheckStatus.UNVERIFIED,
                        expected_summary=ctx.benefit_summary_en or ctx.short_description_en,
                        source_key=source_key,
                        reason=(
                            f"Scheme '{ctx.name_en}' is '{ctx.verification_status}' (or exact payout requires "
                            f"direct official confirmation); claimed amount '{mention.raw_label}' cannot be confirmed automatically."
                        ),
                    )
                )

        findings.extend(
            _check_frequency_claims(
                message_text,
                benefit_mentions_for_freq,
                has_threshold_mentions,
                ctx,
                source_key,
            )
        )
        findings.extend(_check_scope_and_rule_conditions(message_text, ctx, source_key))

        no_docs_match = _NO_DOCS_OR_EKYC_RE.search(message_text)
        if no_docs_match and (ctx.verified_rules or ctx.verified_documents):
            findings.append(
                ClaimComparisonFinding(
                    claim_type="mandatory_requirements",
                    claimed_text=" ".join(no_docs_match.group(0).split()),
                    status=ClaimCheckStatus.CONTRADICTED,
                    expected_summary=(
                        f"{len(ctx.verified_rules)} verified rule(s) and "
                        f"{len(ctx.verified_documents)} verified required document(s)."
                    ),
                    source_key=source_key,
                    reason=(
                        f"Message claims no documents/verification are needed, contradicting verified "
                        f"requirements recorded for {ctx.name_en}."
                    ),
                )
            )

        universal_match = _UNIVERSAL_ELIGIBILITY_RE.search(message_text)
        if universal_match and (ctx.verified_rules or ctx.unverified_rules):
            findings.append(
                ClaimComparisonFinding(
                    claim_type="eligibility_scope",
                    claimed_text=" ".join(universal_match.group(0).split()),
                    status=ClaimCheckStatus.CONTRADICTED,
                    expected_summary=(
                        f"{len(ctx.verified_rules)} verified rule(s) and "
                        f"{len(ctx.unverified_rules)} pending rule(s)."
                    ),
                    source_key=source_key,
                    reason=(
                        f"Message claims everyone qualifies, contradicting statutory eligibility and "
                        f"exclusion conditions for {ctx.name_en}."
                    ),
                )
            )

    return tuple(findings)
