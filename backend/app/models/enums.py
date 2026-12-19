from enum import StrEnum


class VerificationStatus(StrEnum):
    VERIFIED = "VERIFIED"
    PARTIALLY_VERIFIED = "PARTIALLY_VERIFIED"
    UNVERIFIED = "UNVERIFIED"
    OUTDATED = "OUTDATED"


class ReviewStatus(StrEnum):
    VERIFIED = "VERIFIED"
    NEEDS_REVIEW = "NEEDS_REVIEW"
    OUTDATED = "OUTDATED"


class GovernmentLevel(StrEnum):
    CENTRAL = "CENTRAL"
    STATE = "STATE"


class RuleOperator(StrEnum):
    EQ = "EQ"
    NEQ = "NEQ"
    LT = "LT"
    LTE = "LTE"
    GT = "GT"
    GTE = "GTE"
    IN = "IN"
    NOT_IN = "NOT_IN"
    BETWEEN = "BETWEEN"
    EXISTS = "EXISTS"
    CUSTOM = "CUSTOM"


class UserRole(StrEnum):
    CITIZEN = "CITIZEN"
    ADMIN = "ADMIN"
