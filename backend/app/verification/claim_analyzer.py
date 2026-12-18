"""Database-backed claim extraction and cross-checking for forwarded messages."""

from __future__ import annotations

import re

from app.ai.types import GroundedSchemeContext
from app.verification.enums import ClaimCheckStatus
from app.verification.types import ClaimComparisonFinding

_RUPEE_AMOUNT_RE = re.compile(
    r"(?i)(?:₹\s*|rs\.?\s*|inr\s*)(\d[\d,]*)(?:\.\d{1,2})?\b|\b(\d[\d,]*)\s*(?:rupees?)\b"
)
_FEE_CONTEXT_RE = re.compile(r"(?i)\b(?:fee|charge|charges|pay|payment|send)\b|ఫీజు")

_NO_DOCS_OR_EKYC_RE = re.compile(
    r"(?i)\b(?:no\s+documents?\s+(?:required|needed)|without\s+(?:any\s+)?(?:e-?kyc|ekyc|aadhaar|land\s+records?)|no\s+land\s+required)\b|ఎలాంటి\s*పత్రాలు\s*అవసరం\s*లేదు"
)
_UNIVERSAL_ELIGIBILITY_RE = re.compile(
    r"(?i)\b(?:everyone|all\s+citizens|every\s+indian)\s+(?:is\s+eligible|will\s+get|can\s+get)\b|అందరికీ\s*(?:వస్తుంది|అర్హత)"
)


def _extract_rupee_amounts(text: str, *, skip_fee_context: bool = False) -> list[tuple[int, str]]:
    amounts: list[tuple[int, str]] = []
    seen: set[int] = set()
    for match in _RUPEE_AMOUNT_RE.finditer(text):
        digits = (match.group(1) or match.group(2) or "").replace(",", "")
        if not digits:
            continue
        if skip_fee_context:
            window = text[max(0, match.start() - 25) : min(len(text), match.end() + 25)]
            if _FEE_CONTEXT_RE.search(window):
                continue
        value = int(digits)
        if value not in seen:
            seen.add(value)
            amounts.append((value, " ".join(match.group(0).split())))
    return amounts


def _primary_source_key(ctx: GroundedSchemeContext) -> str | None:
    return ctx.sources[0].source_key if ctx.sources else None


def analyze_claims(
    message_text: str,
    matched_schemes: tuple[GroundedSchemeContext, ...],
) -> tuple[ClaimComparisonFinding, ...]:
    """Compare numeric benefit claims and requirement denials against matched DB schemes."""
    if not matched_schemes:
        return ()

    findings: list[ClaimComparisonFinding] = []
    claimed_amounts = _extract_rupee_amounts(message_text, skip_fee_context=True)

    for ctx in matched_schemes:
        source_key = _primary_source_key(ctx)
        benefit_text = " ".join(
            part for part in (ctx.benefit_summary_en or "", ctx.short_description_en) if part
        )
        known_amounts = {val for val, _ in _extract_rupee_amounts(benefit_text)}

        if claimed_amounts:
            if ctx.verification_status == "VERIFIED" and known_amounts:
                for amount, raw_label in claimed_amounts:
                    if amount in known_amounts:
                        findings.append(
                            ClaimComparisonFinding(
                                claim_type="benefit_amount",
                                claimed_text=raw_label,
                                status=ClaimCheckStatus.SUPPORTED,
                                expected_summary=ctx.benefit_summary_en or ctx.short_description_en,
                                source_key=source_key,
                                reason=(
                                    f"Amount '{raw_label}' matches verified benefit figures for "
                                    f"{ctx.name_en}."
                                ),
                            )
                        )
                    else:
                        formatted_known = ", ".join(f"₹{n:,}" for n in sorted(known_amounts))
                        findings.append(
                            ClaimComparisonFinding(
                                claim_type="benefit_amount",
                                claimed_text=raw_label,
                                status=ClaimCheckStatus.CONTRADICTED,
                                expected_summary=ctx.benefit_summary_en or ctx.short_description_en,
                                source_key=source_key,
                                reason=(
                                    f"Claimed amount '{raw_label}' does not match verified DB benefit "
                                    f"figures ({formatted_known}) for {ctx.name_en}."
                                ),
                            )
                        )
            else:
                for _, raw_label in claimed_amounts:
                    findings.append(
                        ClaimComparisonFinding(
                            claim_type="benefit_amount",
                            claimed_text=raw_label,
                            status=ClaimCheckStatus.UNVERIFIED,
                            expected_summary=ctx.benefit_summary_en or ctx.short_description_en,
                            source_key=source_key,
                            reason=(
                                f"Scheme '{ctx.name_en}' is '{ctx.verification_status}' (or exact payout requires direct official confirmation); "
                                f"claimed amount '{raw_label}' cannot be confirmed automatically."
                            ),
                        )
                    )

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
