"""Text normalization and obfuscation cleanup for forwarded scheme messages (Phase 1)."""

from __future__ import annotations

import re
import unicodedata

MIN_MESSAGE_LENGTH = 10
MAX_MESSAGE_LENGTH = 4000

_CONTROL_CHARS_KEEP_NL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
# Zero-width spaces/joiners, soft hyphens, BOM, and bidi directional overrides used to evade filters.
_INVISIBLE_EVASION_RE = re.compile(
    r"[\u00ad\u034f\u061c\u180e\u200b-\u200f\u202a-\u202e\u2060-\u2064\ufeff]"
)
_CONFUSABLE_SPACES_RE = re.compile(r"[\u00a0\u1680\u2000-\u200a\u202f\u205f\u3000]")

# WhatsApp / Telegram copy-paste metadata noise on line prefixes.
_FORWARD_HEADER_RE = re.compile(
    r"(?im)^\s*(?:\[\d{1,2}[/-]\d{1,2}(?:[/-]\d{2,4})?,?\s*\d{1,2}:\d{2}(?:\s*[AP]M)?\]\s*[^:\n]{1,60}:\s*|"
    r"(?:forwarded\s+many\s+times|forwarded\s+message|forwarded\s*:)\s*)"
)
_TELEGRAM_TAG_HEADER_RE = re.compile(r"(?im)^\s*forwarded\s+from\s+[^\n]{1,60}$")

# Defanged / OCR-spaced URL repair helpers.
_DEFANG_SCHEME_RE = re.compile(r"(?i)\bhxxp(s?)\s*(?:\[:\]|:)\s*/\s*/\s*")
_SPACED_SCHEME_RE = re.compile(r"(?i)\bhttp(s?)\s*:\s*/\s*/\s*")
_DEFANG_DOT_RE = re.compile(r"(?i)\s*(?:\[\.\]|\(\.\)|\[dot\]|\(dot\))\s*")
_SPACED_GOV_DOT_RE = re.compile(r"(?i)\b([a-z0-9-]+)\s*\.\s*(gov|nic|org|co|ac|edu)\s*\.\s*(in)\b")
_SPACED_KNOWN_TLD_RE = re.compile(
    r"(?i)\b([a-z0-9-]+)\s*\.\s*(com|org|net|info|xyz|top|click|tk|ml|ga|cf|gq|buzz|work|loan|win|icu|vip|site|online|ly|me|gl|io|app|apk|in)(?=/|\s|$)"
)
_SPACED_URL_SLASH_RE = re.compile(r"(?i)(https?://[a-z0-9.-]+)\s+/\s*([a-z0-9_.-])")

# PII redaction patterns (Aadhaar 4-4-4, Indian mobile, 10-16 digit accounts, short OTP/PIN/CVV codes).
_LONG_PII_DIGITS_RE = re.compile(
    r"(?:\b\d{4}[\s-]?\d{4}[\s-]?\d{4}\b|(?:\+?91[\s-]?)?[6-9]\d{4}[\s-]?\d{5}\b|\b\d{10,16}\b)"
)
_SHORT_SECRET_CODE_RE = re.compile(
    r"(?i)(\b(?:otp|atm\s*pin|upi\s*pin|pin|cvv|passcode)\b|(?:ఓటీపీ|పిన్|ओटीपी|पिन))([^\d\n]{0,12})(\d{3,8}\b)"
)


def redact_sensitive_text(text: str) -> str:
    """Redact phone numbers, Aadhaar/account digits, and OTP/PIN/CVV codes without altering amounts."""
    redacted = _LONG_PII_DIGITS_RE.sub("[redacted-digits]", text)
    redacted = _SHORT_SECRET_CODE_RE.sub(r"\1\2[redacted-code]", redacted)
    return redacted


def _normalize_styled_ascii_chars(text: str) -> str:
    """Convert fancy Unicode styled/fullwidth Latin & digits (e.g., bold spam fonts) safely.

    Leaves Telugu, Devanagari, and standard Unicode scripts untouched.
    """
    out: list[str] = []
    changed = False
    for ch in text:
        code = ord(ch)
        if 0x1D400 <= code <= 0x1D7FF or 0xFF01 <= code <= 0xFF5E:
            mapped = unicodedata.normalize("NFKC", ch)
            out.append(mapped)
            changed = True
        else:
            out.append(ch)
    return "".join(out) if changed else text


def sanitize_forwarded_message(message: str) -> str:
    """Normalize forwarded text safely while stripping evasion chars and enforcing length bounds."""
    if not isinstance(message, str):
        raise ValueError("Message must be a string.")

    cleaned = _INVISIBLE_EVASION_RE.sub("", message)
    cleaned = _CONFUSABLE_SPACES_RE.sub(" ", cleaned)
    cleaned = _normalize_styled_ascii_chars(cleaned)
    cleaned = _CONTROL_CHARS_KEEP_NL_RE.sub(" ", cleaned).replace("\r\n", "\n").replace("\r", "\n")

    lines = [" ".join(line.split()) for line in cleaned.split("\n")]
    normalized = "\n".join(line for line in lines if line).strip()

    if len(normalized) < MIN_MESSAGE_LENGTH:
        raise ValueError(f"Message must be at least {MIN_MESSAGE_LENGTH} characters.")
    if len(normalized) > MAX_MESSAGE_LENGTH:
        raise ValueError(f"Message must not exceed {MAX_MESSAGE_LENGTH} characters.")
    return normalized


def normalize_for_analysis(sanitized_text: str) -> str:
    """Prepare sanitized forwarded/OCR text for URL, phrase, and scheme analyzers.

    Removes WhatsApp/Telegram forward chrome and repairs defanged or OCR-split URLs
    while preserving core message wording and digits for PII-redacted inspection.
    """
    lines: list[str] = []
    for raw_line in sanitized_text.splitlines():
        line = _TELEGRAM_TAG_HEADER_RE.sub("", raw_line)
        line = _FORWARD_HEADER_RE.sub("", line).strip()
        if line:
            lines.append(line)

    text = "\n".join(lines) if lines else sanitized_text
    text = _DEFANG_SCHEME_RE.sub(lambda m: f"http{m.group(1)}://", text)
    text = _SPACED_SCHEME_RE.sub(lambda m: f"http{m.group(1)}://", text)
    text = _DEFANG_DOT_RE.sub(".", text)
    text = _SPACED_GOV_DOT_RE.sub(lambda m: f"{m.group(1)}.{m.group(2)}.{m.group(3)}", text)
    text = _SPACED_KNOWN_TLD_RE.sub(lambda m: f"{m.group(1)}.{m.group(2)}", text)
    text = _SPACED_URL_SLASH_RE.sub(lambda m: f"{m.group(1)}/{m.group(2)}", text)
    return text.strip() or sanitized_text
