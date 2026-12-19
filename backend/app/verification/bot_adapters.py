"""Reusable Telegram & WhatsApp verification adapters (Phase 4).

Both adapters delegate message analysis strictly to the deterministic `verify_forwarded_message`
pipeline without duplicating verification rules or making live external API calls by default.
"""

from __future__ import annotations

import base64
import binascii
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal

from sqlalchemy.orm import Session

from app.verification.enums import MessageChannel, VerificationVerdict
from app.verification.normalizer import MIN_MESSAGE_LENGTH, redact_sensitive_text
from app.verification.ocr_pipeline import (
    DEFAULT_MAX_SCREENSHOT_BYTES,
    ImageValidationError,
    OcrEngine,
    OcrExtractionError,
    OcrUnavailableError,
    preprocess_ocr_text,
    validate_uploaded_image,
)
from app.verification.types import MessageVerificationResult, VerificationLanguage
from app.verification.verifier import verify_forwarded_message

_TELEGRAM_START_RE = re.compile(r"^/start(?:@[A-Za-z0-9_]+)?\b", re.IGNORECASE)
_TELEGRAM_HELP_RE = re.compile(r"^/help(?:@[A-Za-z0-9_]+)?\b", re.IGNORECASE)
_TELEGRAM_VERIFY_CMD_RE = re.compile(r"^/verify(?:_(te|hi|en))?(?:@[A-Za-z0-9_]+)?\b(.*)$", re.IGNORECASE | re.DOTALL)
_GREETING_RE = re.compile(
    r"^(?:hi+|hello+|hey+|start|namaste|namaskaram|good\s+(?:morning|afternoon|evening)|"
    r"హలో|నమస్తే|నమస్కారం|नमस्ते|नमस्कार|हेलो)[!.?,\s]*$",
    re.IGNORECASE,
)

_VERDICT_LABELS: dict[VerificationLanguage, dict[VerificationVerdict, str]] = {
    "en": {
        VerificationVerdict.LIKELY_GENUINE: "LIKELY GENUINE",
        VerificationVerdict.MISLEADING: "MISLEADING",
        VerificationVerdict.LIKELY_FAKE: "LIKELY FAKE / SCAM RISK",
        VerificationVerdict.UNKNOWN_NEEDS_REVIEW: "UNKNOWN (NEEDS REVIEW)",
    },
    "te": {
        VerificationVerdict.LIKELY_GENUINE: "నమ్మదగిన సమాచారం (LIKELY GENUINE)",
        VerificationVerdict.MISLEADING: "తప్పుదోవ పట్టించే సమాచారం (MISLEADING)",
        VerificationVerdict.LIKELY_FAKE: "నకిలీ / మోసం ప్రమాదం (LIKELY FAKE)",
        VerificationVerdict.UNKNOWN_NEEDS_REVIEW: "ధృవీకరణ అవసరం (UNKNOWN - NEEDS REVIEW)",
    },
    "hi": {
        VerificationVerdict.LIKELY_GENUINE: "संभवतः प्रामाणिक (LIKELY GENUINE)",
        VerificationVerdict.MISLEADING: "भ्रामक जानकारी (MISLEADING)",
        VerificationVerdict.LIKELY_FAKE: "संभावित फर्जी / धोखाधड़ी जोखिम (LIKELY FAKE)",
        VerificationVerdict.UNKNOWN_NEEDS_REVIEW: "सत्यापन आवश्यक (UNKNOWN - NEEDS REVIEW)",
    },
}

_SECTION_LABELS: dict[VerificationLanguage, dict[str, str]] = {
    "en": {
        "header": "SchemeProof AI Verification",
        "risk": "Risk Score",
        "confidence": "Confidence",
        "scheme": "Matched Scheme",
        "no_scheme": "No verified scheme matched directly",
        "reasons": "Key Reasons",
        "sources": "Official Links",
        "advice": "Safety Advice",
        "welcome": (
            "Welcome to SchemeProof AI!\n\n"
            "I help you check whether forwarded government scheme messages are genuine, misleading, or fake.\n\n"
            "How to use:\n"
            "- Forward or paste any WhatsApp/Telegram scheme message here\n"
            "- Or send a screenshot image of the message\n"
            "- Optional commands: /verify <message>, /verify_te <message>, /verify_hi <message>, /help\n\n"
            "English, Telugu, and Hindi are supported automatically."
        ),
        "help": (
            "Forward any government scheme WhatsApp/Telegram message (or use /verify <message>, "
            "/verify_te <message>, /verify_hi <message>) to check official links, claims, and scam patterns."
        ),
        "unsupported": (
            "Text or image-with-caption is required here. To scan a screenshot without text, "
            "upload it to SchemeProof AI screenshot verification (/api/v1/verify/screenshot) or paste its text."
        ),
        "too_short": (
            f"Please send at least {MIN_MESSAGE_LENGTH} characters of scheme message text so it can be verified safely."
        ),
        "ocr_unavailable": (
            "Screenshot OCR is unavailable on this server right now. Please paste the message text directly "
            "or install Tesseract OCR (eng, tel, hin)."
        ),
        "ocr_failed": (
            "Could not extract readable text from that screenshot. Try a clearer PNG/JPEG image or paste the text."
        ),
        "invalid_image": (
            "The uploaded image is invalid, unsupported, or too large. Please send a PNG, JPEG, or WebP screenshot."
        ),
        "remote_photo_needs_bot": (
            "Received a Telegram photo reference, but downloading remote Telegram media requires a configured "
            "Bot API token/file fetcher. Forward the text or upload the screenshot via /api/v1/verify/screenshot."
        ),
    },
    "te": {
        "header": "SchemeProof AI సందేశ నిర్ధారణ",
        "risk": "రిస్క్ స్కోర్",
        "confidence": "విశ్వసనీయత",
        "scheme": "సరిపోలిన పథకం",
        "no_scheme": "ధృవీకరించబడిన పథకం నేరుగా గుర్తించబడలేదు",
        "reasons": "ప్రధాన కారణాలు",
        "sources": "అధికారిక లింకులు",
        "advice": "భద్రతా సూచనలు",
        "welcome": (
            "SchemeProof AI కు స్వాగతం!\n\n"
            "ఫార్వర్డ్ చేయబడిన ప్రభుత్వ పథక సందేశాలు నిజమైనవా, తప్పుదోవ పట్టించేవా లేదా నకిలీవా అని నేను తనిఖీ చేస్తాను.\n\n"
            "ఎలా ఉపయోగించాలి:\n"
            "- ఏదైనా WhatsApp/Telegram పథక సందేశాన్ని ఇక్కడ ఫార్వర్డ్ లేదా పేస్ట్ చేయండి\n"
            "- లేదా ఆ సందేశ స్క్రీన్‌షాట్ చిత్రాన్ని పంపండి\n"
            "- ఐచ్ఛిక కమాండ్‌లు: /verify <సందేశం>, /verify_te <సందేశం>, /verify_hi <సందేశం>, /help\n\n"
            "ఇంగ్లీష్, తెలుగు మరియు హిందీ భాషలకు స్వయంచాలకంగా మద్దతు ఉంది."
        ),
        "help": (
            "ఏదైనా ప్రభుత్వ పథక సందేశాన్ని ఇక్కడ ఫార్వార్డ్ చేయండి (లేదా /verify <సందేశం>, "
            "/verify_te <సందేశం>, /verify_hi <సందేశం> ఉపయోగించండి)."
        ),
        "unsupported": (
            "నిర్ధారణ కోసం సందేశ టెక్స్ట్ అవసరం. టెక్స్ట్ లేని స్క్రీన్‌షాట్ అయితే "
            "SchemeProof AI స్క్రీన్‌షాట్ వెరిఫికేషన్ (/api/v1/verify/screenshot) ఉపయోగించండి."
        ),
        "too_short": f"దయచేసి కనీసం {MIN_MESSAGE_LENGTH} అక్షరాల పథక సందేశాన్ని పంపండి.",
        "ocr_unavailable": (
            "ఈ సర్వర్‌లో స్క్రీన్‌షాట్ OCR ప్రస్తుతం అందుబాటులో లేదు. దయచేసి సందేశ టెక్స్ట్‌ను నేరుగా పంపండి."
        ),
        "ocr_failed": (
            "ఆ స్క్రీన్‌షాట్ నుండి స్పష్టమైన టెక్స్ట్ సేకరించలేకపోయాము. స్పష్టమైన PNG/JPEG చిత్రాన్ని పంపండి లేదా టెక్స్ట్ పేస్ట్ చేయండి."
        ),
        "invalid_image": (
            "అప్‌లోడ్ చేసిన చిత్రం చెల్లదు లేదా పెద్దది. PNG, JPEG లేదా WebP స్క్రీన్‌షాట్ పంపండి."
        ),
        "remote_photo_needs_bot": (
            "టెలిగ్రామ్ ఫోటో డౌన్‌లోడ్ చేయడానికి Bot API టోకెన్ అవసరం. దయచేసి టెక్స్ట్ ఫార్వర్డ్ చేయండి లేదా /api/v1/verify/screenshot లో స్క్రీన్‌షాట్ అప్‌లోడ్ చేయండి."
        ),
    },
    "hi": {
        "header": "SchemeProof AI संदेश सत्यापन",
        "risk": "जोखिम स्कोर",
        "confidence": "विश्वसनीयता",
        "scheme": "मिलती योजना",
        "no_scheme": "कोई सत्यापित योजना सीधे नहीं मिली",
        "reasons": "मुख्य कारण",
        "sources": "आधिकारिक लिंक",
        "advice": "सुरक्षा सलाह",
        "welcome": (
            "SchemeProof AI में आपका स्वागत है!\n\n"
            "मैं यह जाँचने में मदद करता हूँ कि फ़ॉरवर्ड किए गए सरकारी योजना संदेश असली हैं, भ्रामक हैं या नकली।\n\n"
            "कैसे उपयोग करें:\n"
            "- किसी भी WhatsApp/Telegram योजना संदेश को यहाँ फ़ॉरवर्ड या पेस्ट करें\n"
            "- या संदेश का स्क्रीनशॉट भेजें\n"
            "- वैकल्पिक कमांड: /verify <संदेश>, /verify_te <संदेश>, /verify_hi <संदेश>, /help\n\n"
            "अंग्रेज़ी, तेलुगु और हिंदी स्वतः समर्थित हैं।"
        ),
        "help": (
            "सत्यापन के लिए किसी भी सरकारी योजना का संदेश यहाँ भेजें (या /verify <संदेश>, "
            "/verify_te <संदेश>, /verify_hi <संदेश> का उपयोग करें)।"
        ),
        "unsupported": (
            "यहाँ सत्यापन के लिए संदेश टेक्स्ट आवश्यक है। बिना टेक्स्ट वाले स्क्रीनशॉट के लिए "
            "SchemeProof AI स्क्रीनशॉट सत्यापन (/api/v1/verify/screenshot) का उपयोग करें।"
        ),
        "too_short": f"कृपया सत्यापन के लिए कम से कम {MIN_MESSAGE_LENGTH} अक्षरों का संदेश भेजें।",
        "ocr_unavailable": (
            "इस सर्वर पर स्क्रीनशॉट OCR अभी उपलब्ध नहीं है। कृपया संदेश टेक्स्ट सीधे भेजें।"
        ),
        "ocr_failed": (
            "उस स्क्रीनशॉट से स्पष्ट टेक्स्ट नहीं निकाला जा सका। कृपया स्पष्ट PNG/JPEG छवि भेजें या टेक्स्ट पेस्ट करें।"
        ),
        "invalid_image": (
            "अपलोड की गई छवि अमान्य, असमर्थित या बहुत बड़ी है। कृपया PNG, JPEG या WebP स्क्रीनशॉट भेजें।"
        ),
        "remote_photo_needs_bot": (
            "टेलीग्राम फ़ोटो डाउनलोड करने के लिए Bot API टोकन आवश्यक है। कृपया टेक्स्ट फ़ॉरवर्ड करें या /api/v1/verify/screenshot पर स्क्रीनशॉट अपलोड करें।"
        ),
    },
}


@dataclass(frozen=True)
class BotVerificationReply:
    platform: Literal["telegram", "whatsapp"]
    action: Literal["verified", "help", "unsupported", "validation_error"]
    reply_text: str
    language: VerificationLanguage
    chat_id: str | None = None
    reply_to_message_id: str | None = None
    verification: MessageVerificationResult | None = None
    ocr_used: bool = False


def _normalize_language(code: str | None, fallback: VerificationLanguage = "en") -> VerificationLanguage:
    if not code:
        return fallback
    lowered = code.strip().lower()
    if lowered.startswith("te"):
        return "te"
    if lowered.startswith("hi"):
        return "hi"
    if lowered.startswith("en"):
        return "en"
    return fallback


def _detect_script_language(text: str) -> VerificationLanguage | None:
    """Detect Telugu or Devanagari (Hindi) script from raw message text."""
    te_count = sum(1 for ch in text if "\u0C00" <= ch <= "\u0C7F")
    hi_count = sum(1 for ch in text if "\u0900" <= ch <= "\u097F")
    if te_count >= 3 and te_count >= hi_count:
        return "te"
    if hi_count >= 3:
        return "hi"
    return None


def _format_bot_reply(
    result: MessageVerificationResult,
    *,
    bold_markers: bool,
    max_length: int,
) -> str:
    lang = result.language
    labels = _SECTION_LABELS[lang]
    verdict_text = _VERDICT_LABELS[lang][result.verdict]

    def _b(text: str) -> str:
        return f"*{text}*" if bold_markers else text

    scheme_line = labels["no_scheme"]
    if result.matched_schemes:
        formatted_schemes = []
        for s in result.matched_schemes[:2]:
            name = s.name_te if (lang == "te" and s.name_te) else s.name_en
            formatted_schemes.append(f"{name} [{s.verification_status}]")
        scheme_line = "; ".join(formatted_schemes)

    lines: list[str] = [
        _b(labels["header"]),
        f"{_b(verdict_text)}",
        f"{labels['risk']}: {result.risk_score}/100 | {labels['confidence']}: {result.confidence_level.value}",
        result.summary,
        f"{labels['scheme']}: {scheme_line}",
    ]

    if result.indicators:
        lines.append("")
        lines.append(_b(f"{labels['reasons']}:"))
        for ind in result.indicators[:3]:
            lines.append(f"- {ind.title}: {ind.detail}")

    if result.official_sources:
        lines.append("")
        lines.append(_b(f"{labels['sources']}:"))
        seen_urls: set[str] = set()
        for src in result.official_sources:
            if src.url and src.url not in seen_urls:
                seen_urls.add(src.url)
                lines.append(f"- {src.url}")
                if len(seen_urls) >= 2:
                    break

    if result.recommended_actions:
        lines.append("")
        lines.append(_b(f"{labels['advice']}:"))
        for action in result.recommended_actions[:2]:
            lines.append(f"- {action}")

    lines.append("")
    lines.append(result.disclaimer)

    rendered = redact_sensitive_text("\n".join(lines).strip())
    if len(rendered) <= max_length:
        return rendered
    return rendered[: max(0, max_length - 3)].rstrip() + "..."


def format_telegram_reply(result: MessageVerificationResult, *, max_length: int = 4000) -> str:
    """Format a verification result cleanly for Telegram messages (<= 4096 chars)."""
    bounded = min(max(max_length, 200), 4096)
    return _format_bot_reply(result, bold_markers=False, max_length=bounded)


def format_whatsapp_reply(result: MessageVerificationResult, *, max_length: int = 1500) -> str:
    """Format a compact citizen-friendly verification reply suitable for WhatsApp."""
    bounded = min(max(max_length, 200), 4000)
    return _format_bot_reply(result, bold_markers=True, max_length=bounded)


def _extract_telegram_image_input(
    message_obj: dict[str, Any],
) -> tuple[bytes | None, str | None, str | None, str | None, bool]:
    """Extract (inline_bytes, content_type, filename, remote_file_id, has_image_attachment)."""
    data_prefix_re = re.compile(r"^data:([^;,]+);base64,", re.IGNORECASE)
    photo = message_obj.get("photo")
    doc = message_obj.get("document")

    candidate: dict[str, Any] | None = None
    if isinstance(photo, list) and photo:
        last_item = photo[-1]
        if isinstance(last_item, dict):
            candidate = last_item
    elif isinstance(photo, dict):
        candidate = photo
    elif isinstance(doc, dict):
        mime = str(doc.get("mime_type") or "").lower()
        if mime.startswith("image/") or isinstance(doc.get("image_base64"), str):
            candidate = doc

    if candidate is None:
        return None, None, None, None, False

    ct = candidate.get("mime_type") or candidate.get("content_type")
    content_type = str(ct).strip().lower() if isinstance(ct, str) and ct.strip() else None
    fn = candidate.get("file_name") or candidate.get("filename")
    filename = str(fn).strip() if isinstance(fn, str) and fn.strip() else None
    fid = candidate.get("file_id")
    file_id = str(fid).strip() if isinstance(fid, str) and fid.strip() else None

    raw_b64 = candidate.get("image_base64")
    if isinstance(raw_b64, str) and raw_b64.strip():
        stripped_b64 = raw_b64.strip()
        m = data_prefix_re.match(stripped_b64)
        if m:
            if not content_type:
                content_type = m.group(1).strip().lower()
            stripped_b64 = stripped_b64[m.end() :].strip()
        try:
            return base64.b64decode(stripped_b64, validate=True), content_type, filename, file_id, True
        except (binascii.Error, ValueError):
            return b"", content_type, filename, file_id, True

    return None, content_type, filename, file_id, True


def handle_telegram_update(
    session: Session,
    update_payload: dict[str, Any],
    *,
    default_language: VerificationLanguage = "en",
    ocr_engine: OcrEngine | None = None,
    image_fetcher: Callable[[str], tuple[bytes, str | None]] | None = None,
    max_upload_bytes: int = DEFAULT_MAX_SCREENSHOT_BYTES,
) -> BotVerificationReply:
    """Verify an incoming Telegram Bot Update payload (text or image) using the shared R1 verifier.

    Does not send network requests directly; callers can forward `reply_text` via Bot API or
    return it from a webhook handler. Supports inline `image_base64` for local zero-credential
    screenshot testing and an injectable `image_fetcher(file_id)` hook for live Bot API deployments.
    """
    message_obj = update_payload.get("message") or update_payload.get("edited_message")
    if not isinstance(message_obj, dict):
        return BotVerificationReply(
            platform="telegram",
            action="unsupported",
            reply_text=_SECTION_LABELS[default_language]["unsupported"],
            language=default_language,
        )

    chat = message_obj.get("chat")
    chat_id = str(chat["id"]) if isinstance(chat, dict) and "id" in chat else None
    msg_id = str(message_obj["message_id"]) if "message_id" in message_obj else None
    sender = message_obj.get("from")
    sender_lang_code = sender.get("language_code") if isinstance(sender, dict) else None
    inferred_lang = _normalize_language(
        sender_lang_code,
        fallback=default_language,
    )
    has_explicit_lang = isinstance(update_payload.get("language"), str) or (
        isinstance(sender, dict) and _normalize_language(sender_lang_code, fallback="en") != "en"
    )
    if isinstance(update_payload.get("language"), str):
        inferred_lang = _normalize_language(update_payload.get("language"), fallback=inferred_lang)

    inline_bytes, img_ct, img_fn, remote_file_id, has_image = _extract_telegram_image_input(message_obj)
    raw_caption = message_obj.get("caption")
    raw_text_field = message_obj.get("text")

    # 1. Handle attached screenshot/photo when binary bytes or a file_fetcher are available.
    if has_image:
        if not has_explicit_lang and isinstance(raw_caption, str):
            detected_cap_lang = _detect_script_language(raw_caption)
            if detected_cap_lang is not None:
                inferred_lang = detected_cap_lang
        image_bytes = inline_bytes
        if image_bytes is None and remote_file_id and image_fetcher is not None:
            try:
                fetched_bytes, fetched_ct = image_fetcher(remote_file_id)
                image_bytes = fetched_bytes
                if fetched_ct and not img_ct:
                    img_ct = fetched_ct
            except Exception:
                return BotVerificationReply(
                    platform="telegram",
                    action="unsupported",
                    reply_text=_SECTION_LABELS[inferred_lang]["ocr_failed"],
                    language=inferred_lang,
                    chat_id=chat_id,
                    reply_to_message_id=msg_id,
                )

        if image_bytes is not None:
            if ocr_engine is None or not ocr_engine.is_available():
                return BotVerificationReply(
                    platform="telegram",
                    action="unsupported",
                    reply_text=_SECTION_LABELS[inferred_lang]["ocr_unavailable"],
                    language=inferred_lang,
                    chat_id=chat_id,
                    reply_to_message_id=msg_id,
                )
            try:
                validated = validate_uploaded_image(
                    image_bytes,
                    content_type=img_ct,
                    filename=img_fn,
                    max_bytes=max_upload_bytes,
                )
                extraction = ocr_engine.extract_text(validated, language=inferred_lang)
                prep = preprocess_ocr_text(extraction.raw_text)
            except ImageValidationError as exc:
                msg_key = "ocr_failed" if exc.code == "ocr_no_readable_text" else "invalid_image"
                return BotVerificationReply(
                    platform="telegram",
                    action="validation_error",
                    reply_text=_SECTION_LABELS[inferred_lang][msg_key],
                    language=inferred_lang,
                    chat_id=chat_id,
                    reply_to_message_id=msg_id,
                )
            except OcrUnavailableError:
                return BotVerificationReply(
                    platform="telegram",
                    action="unsupported",
                    reply_text=_SECTION_LABELS[inferred_lang]["ocr_unavailable"],
                    language=inferred_lang,
                    chat_id=chat_id,
                    reply_to_message_id=msg_id,
                )
            except OcrExtractionError:
                return BotVerificationReply(
                    platform="telegram",
                    action="unsupported",
                    reply_text=_SECTION_LABELS[inferred_lang]["ocr_failed"],
                    language=inferred_lang,
                    chat_id=chat_id,
                    reply_to_message_id=msg_id,
                )

            combined = prep.normalized_ocr_text
            if isinstance(raw_caption, str) and raw_caption.strip():
                combined = f"{raw_caption.strip()}\n{prep.normalized_ocr_text}"[:4000]

            result = verify_forwarded_message(
                session,
                combined,
                channel=MessageChannel.OCR_TEXT,
                language=inferred_lang,
            )
            return BotVerificationReply(
                platform="telegram",
                action="verified",
                reply_text=format_telegram_reply(result),
                language=inferred_lang,
                chat_id=chat_id,
                reply_to_message_id=msg_id,
                verification=result,
                ocr_used=True,
            )

        # Remote photo without caption and without configured image_fetcher -> honest fallback.
        if not (isinstance(raw_caption, str) and raw_caption.strip()):
            return BotVerificationReply(
                platform="telegram",
                action="unsupported",
                reply_text=_SECTION_LABELS[inferred_lang]["remote_photo_needs_bot"],
                language=inferred_lang,
                chat_id=chat_id,
                reply_to_message_id=msg_id,
            )

    raw_text = raw_text_field or raw_caption
    if not isinstance(raw_text, str) or not raw_text.strip():
        return BotVerificationReply(
            platform="telegram",
            action="unsupported",
            reply_text=_SECTION_LABELS[inferred_lang]["unsupported"],
            language=inferred_lang,
            chat_id=chat_id,
            reply_to_message_id=msg_id,
        )

    stripped = raw_text.strip()
    if _TELEGRAM_START_RE.match(stripped):
        return BotVerificationReply(
            platform="telegram",
            action="help",
            reply_text=_SECTION_LABELS[inferred_lang]["welcome"],
            language=inferred_lang,
            chat_id=chat_id,
            reply_to_message_id=msg_id,
        )

    if _TELEGRAM_HELP_RE.match(stripped):
        return BotVerificationReply(
            platform="telegram",
            action="help",
            reply_text=_SECTION_LABELS[inferred_lang]["help"],
            language=inferred_lang,
            chat_id=chat_id,
            reply_to_message_id=msg_id,
        )

    if _GREETING_RE.match(stripped):
        greet_lang = inferred_lang
        if not has_explicit_lang:
            detected_greet_lang = _detect_script_language(stripped)
            if detected_greet_lang is not None:
                greet_lang = detected_greet_lang
        return BotVerificationReply(
            platform="telegram",
            action="help",
            reply_text=_SECTION_LABELS[greet_lang]["welcome"],
            language=greet_lang,
            chat_id=chat_id,
            reply_to_message_id=msg_id,
        )

    lang = inferred_lang
    candidate_text = stripped
    cmd_match = _TELEGRAM_VERIFY_CMD_RE.match(stripped)
    cmd_lang: str | None = None
    if cmd_match:
        cmd_lang = cmd_match.group(1)
        if cmd_lang:
            lang = _normalize_language(cmd_lang, fallback=inferred_lang)
        candidate_text = cmd_match.group(2).strip()
        if not candidate_text:
            return BotVerificationReply(
                platform="telegram",
                action="help",
                reply_text=_SECTION_LABELS[lang]["help"],
                language=lang,
                chat_id=chat_id,
                reply_to_message_id=msg_id,
            )

    if not cmd_lang and not has_explicit_lang:
        detected_lang = _detect_script_language(candidate_text)
        if detected_lang is not None:
            lang = detected_lang

    try:
        result = verify_forwarded_message(
            session,
            candidate_text,
            channel=MessageChannel.TELEGRAM,
            language=lang,
        )
    except ValueError:
        return BotVerificationReply(
            platform="telegram",
            action="validation_error",
            reply_text=_SECTION_LABELS[lang]["too_short"],
            language=lang,
            chat_id=chat_id,
            reply_to_message_id=msg_id,
        )

    return BotVerificationReply(
        platform="telegram",
        action="verified",
        reply_text=format_telegram_reply(result),
        language=lang,
        chat_id=chat_id,
        reply_to_message_id=msg_id,
        verification=result,
    )


def _extract_whatsapp_fields(
    payload: dict[str, Any],
    *,
    default_language: VerificationLanguage,
) -> tuple[str | None, str | None, str | None, VerificationLanguage, bool]:
    """Extract (text, sender_id, message_id, language, is_non_text_media) from normalized or Cloud API payloads."""
    lang = _normalize_language(payload.get("language") if isinstance(payload.get("language"), str) else None, fallback=default_language)
    if "text" in payload:
        text_val = payload.get("text")
        sender = str(payload["from"]) if payload.get("from") is not None else None
        msg_id = str(payload["message_id"]) if payload.get("message_id") is not None else None
        if isinstance(text_val, str):
            return text_val, sender, msg_id, lang, False
        if isinstance(text_val, dict) and isinstance(text_val.get("body"), str):
            return text_val["body"], sender, msg_id, lang, False
        return None, sender, msg_id, lang, True

    entries = payload.get("entry")
    if isinstance(entries, list) and entries:
        first_entry = entries[0] if isinstance(entries[0], dict) else {}
        changes = first_entry.get("changes")
        if isinstance(changes, list) and changes:
            first_change = changes[0] if isinstance(changes[0], dict) else {}
            value = first_change.get("value")
            if isinstance(value, dict):
                messages = value.get("messages")
                if isinstance(messages, list) and messages:
                    msg = messages[0] if isinstance(messages[0], dict) else {}
                    sender = str(msg["from"]) if msg.get("from") is not None else None
                    msg_id = str(msg["id"]) if msg.get("id") is not None else None
                    msg_type = msg.get("type")
                    if msg_type == "text" and isinstance(msg.get("text"), dict):
                        body = msg["text"].get("body")
                        if isinstance(body, str):
                            return body, sender, msg_id, lang, False
                    if msg_type == "image" and isinstance(msg.get("image"), dict):
                        caption = msg["image"].get("caption")
                        if isinstance(caption, str) and caption.strip():
                            return caption, sender, msg_id, lang, False
                    return None, sender, msg_id, lang, True

    return None, None, None, lang, True


def handle_whatsapp_payload(
    session: Session,
    payload: dict[str, Any],
    *,
    default_language: VerificationLanguage = "en",
) -> BotVerificationReply:
    """Verify an incoming WhatsApp text or Cloud-API-shaped webhook payload using R1.

    Note: This is a reusable preparation adapter only; live WhatsApp message delivery requires
    external Meta Cloud API or Twilio webhook credentials configured outside this local build.
    """
    text, sender_id, msg_id, lang, is_non_text = _extract_whatsapp_fields(
        payload,
        default_language=default_language,
    )
    if is_non_text or not isinstance(text, str) or not text.strip():
        return BotVerificationReply(
            platform="whatsapp",
            action="unsupported",
            reply_text=_SECTION_LABELS[lang]["unsupported"],
            language=lang,
            chat_id=sender_id,
            reply_to_message_id=msg_id,
        )

    stripped = text.strip()
    if stripped.lower() in {"hi", "hello", "help", "start", "/help", "/start"}:
        return BotVerificationReply(
            platform="whatsapp",
            action="help",
            reply_text=_SECTION_LABELS[lang]["help"],
            language=lang,
            chat_id=sender_id,
            reply_to_message_id=msg_id,
        )

    try:
        result = verify_forwarded_message(
            session,
            stripped,
            channel=MessageChannel.WHATSAPP,
            language=lang,
        )
    except ValueError:
        return BotVerificationReply(
            platform="whatsapp",
            action="validation_error",
            reply_text=_SECTION_LABELS[lang]["too_short"],
            language=lang,
            chat_id=sender_id,
            reply_to_message_id=msg_id,
        )

    return BotVerificationReply(
        platform="whatsapp",
        action="verified",
        reply_text=format_whatsapp_reply(result),
        language=lang,
        chat_id=sender_id,
        reply_to_message_id=msg_id,
        verification=result,
    )
