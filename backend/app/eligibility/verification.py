from app.eligibility.schemas import LoadedRule, LoadedScheme
from app.models.enums import ReviewStatus, VerificationStatus


def is_rule_verified(rule: LoadedRule) -> bool:
    """Only rules explicitly marked VERIFIED may drive deterministic pass/fail outcomes."""
    return rule.review_status == ReviewStatus.VERIFIED


def can_scheme_produce_definitive_decision(scheme: LoadedScheme) -> bool:
    """UNVERIFIED or OUTDATED schemes cannot produce definitive decisions."""
    return scheme.verification_status in {
        VerificationStatus.VERIFIED,
        VerificationStatus.PARTIALLY_VERIFIED,
    }


def can_scheme_produce_eligible(scheme: LoadedScheme) -> bool:
    """Only fully VERIFIED schemes can yield a definitive ELIGIBLE outcome."""
    return scheme.verification_status == VerificationStatus.VERIFIED


def get_scheme_manual_review_reason(scheme: LoadedScheme) -> str | None:
    """Return an explicit reason if the scheme requires MANUAL_REVIEW before rule decisions."""
    if not scheme.is_active:
        return "Scheme is currently marked inactive and requires manual verification."
    if scheme.verification_status == VerificationStatus.UNVERIFIED:
        return "Scheme verification status is UNVERIFIED; definitive eligibility cannot be determined."
    if scheme.verification_status == VerificationStatus.OUTDATED:
        return "Scheme verification status is OUTDATED; rules must be re-verified against official sources."
    if len(scheme.eligibility_rules) == 0:
        return "Scheme has no configured eligibility rules and requires manual review."
    return None
