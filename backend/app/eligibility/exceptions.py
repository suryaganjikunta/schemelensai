class EligibilityError(Exception):
    """Base exception for eligibility engine failures."""


class ApplicantValidationError(EligibilityError):
    """Raised when applicant input fails structural or domain validation."""

    def __init__(self, errors: list[str]) -> None:
        self.errors = errors
        super().__init__("; ".join(errors))


class InvalidSchemeConfigError(EligibilityError):
    """Raised when a scheme definition is structurally invalid."""

    def __init__(self, scheme_slug: str | None, reasons: list[str]) -> None:
        self.scheme_slug = scheme_slug
        self.reasons = reasons
        label = scheme_slug or "<unknown>"
        super().__init__(f"Invalid scheme configuration for '{label}': {'; '.join(reasons)}")
