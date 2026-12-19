"""FastAPI endpoints for forwarded message, screenshot OCR, and bot verification."""

from __future__ import annotations

import base64
import binascii
import hmac
import json
import re
from typing import cast

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.core.config import Settings, settings as default_settings
from app.core.database import get_db
from app.core.responses import envelope
from app.schemas.api import (
    MessageVerifyRequest,
    OcrCapabilityResponse,
    ScreenshotVerifyRequest,
)
from app.security.dependencies import enforce_verify_rate_limit
from app.services import (
    verify_message,
    verify_screenshot_bytes,
    verify_telegram_webhook_update,
)
from app.verification import (
    ALLOWED_IMAGE_MEDIA_TYPES,
    ImageValidationError,
    OcrEngine,
    OcrExtractionError,
    OcrUnavailableError,
    SchemeNotFoundError,
    TelegramApiError,
    TelegramBotClient,
    TelegramUpdateDeduplicator,
    get_ocr_capability_status,
    load_saved_evaluation_metrics,
    resolve_ocr_engine,
)
from app.verification.types import VerificationLanguage

router = APIRouter(tags=["verification"])

_ALLOWED_LANGS = {"en", "te", "hi"}
_BOUNDARY_RE = re.compile(r'boundary=(?:"([^"]+)"|([^;\s]+))', re.IGNORECASE)
_NAME_RE = re.compile(rb'name="([^"]+)"', re.IGNORECASE)
_FILENAME_RE = re.compile(rb'filename="([^"]*)"', re.IGNORECASE)
_DATA_URL_PREFIX_RE = re.compile(r"^data:([^;,]+);base64,", re.IGNORECASE)


def get_app_settings(request: Request) -> Settings:
    return getattr(request.app.state, "settings", default_settings)


def get_ocr_engine(request: Request) -> OcrEngine:
    return resolve_ocr_engine(get_app_settings(request))


def _validate_language(value: str | None) -> VerificationLanguage:
    cleaned = (value or "en").strip().lower()
    if cleaned not in _ALLOWED_LANGS:
        raise HTTPException(status_code=422, detail="language must be one of 'en', 'te', or 'hi'.")
    return cast(VerificationLanguage, cleaned)


def _decode_base64_image(raw_value: str, declared_content_type: str | None) -> tuple[bytes, str | None]:
    candidate = raw_value.strip()
    inferred_type = declared_content_type
    prefix_match = _DATA_URL_PREFIX_RE.match(candidate)
    if prefix_match:
        if not inferred_type:
            inferred_type = prefix_match.group(1).strip().lower()
        candidate = candidate[prefix_match.end() :].strip()

    try:
        decoded = base64.b64decode(candidate, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise HTTPException(status_code=422, detail="Invalid base64 image payload.") from exc
    return decoded, inferred_type


def _parse_multipart_screenshot(
    body: bytes,
    content_type_header: str,
) -> tuple[bytes, str | None, str | None, VerificationLanguage, str | None]:
    match = _BOUNDARY_RE.search(content_type_header)
    if not match:
        raise HTTPException(status_code=400, detail="Missing multipart boundary header.")
    boundary_str = match.group(1) or match.group(2)
    delimiter = b"--" + boundary_str.encode("latin-1", errors="ignore")

    file_bytes: bytes | None = None
    file_content_type: str | None = None
    filename: str | None = None
    language_val: str | None = None
    scheme_slug_val: str | None = None

    for part in body.split(delimiter)[1:]:
        if part.startswith(b"--"):
            break
        if part.startswith(b"\r\n"):
            part = part[2:]
        elif part.startswith(b"\n"):
            part = part[1:]
        if part.endswith(b"\r\n"):
            part = part[:-2]
        elif part.endswith(b"\n"):
            part = part[:-1]

        header_sep = b"\r\n\r\n" if b"\r\n\r\n" in part else (b"\n\n" if b"\n\n" in part else None)
        if header_sep is None:
            continue
        raw_headers, content = part.split(header_sep, 1)

        disp_name: str | None = None
        part_filename: str | None = None
        part_ct: str | None = None
        for header_line in raw_headers.splitlines():
            lower_line = header_line.lower()
            if lower_line.startswith(b"content-disposition:"):
                name_m = _NAME_RE.search(header_line)
                if name_m:
                    disp_name = name_m.group(1).decode("utf-8", errors="ignore")
                fn_m = _FILENAME_RE.search(header_line)
                if fn_m:
                    part_filename = fn_m.group(1).decode("utf-8", errors="ignore") or None
            elif lower_line.startswith(b"content-type:"):
                part_ct = header_line.split(b":", 1)[1].decode("utf-8", errors="ignore").strip() or None

        if disp_name in {"file", "image", "screenshot"}:
            file_bytes = content
            file_content_type = part_ct
            filename = part_filename
        elif disp_name == "language":
            language_val = content.decode("utf-8", errors="ignore").strip()
        elif disp_name == "scheme_slug":
            cleaned_slug = content.decode("utf-8", errors="ignore").strip()
            scheme_slug_val = cleaned_slug or None

    if file_bytes is None:
        raise HTTPException(
            status_code=422,
            detail="Multipart upload must include a 'file' or 'image' field.",
        )

    return file_bytes, file_content_type, filename, _validate_language(language_val), scheme_slug_val


@router.post("/verify", dependencies=[Depends(enforce_verify_rate_limit)])
def verify_forwarded_scheme_message(
    payload: MessageVerifyRequest,
    response: Response,
    db: Session = Depends(get_db),
):
    response.headers["Cache-Control"] = "no-store"
    try:
        result = verify_message(db, payload)
    except SchemeNotFoundError as exc:
        raise HTTPException(
            status_code=404,
            detail=f"Scheme '{payload.scheme_slug}' not found",
        ) from exc
    return envelope(result.model_dump(mode="json"))


@router.get("/verify/evaluation")
def get_r2_evaluation_metrics(response: Response):
    """Serve persisted R2 held-out evaluation metrics JSON without hardcoding values."""
    response.headers["Cache-Control"] = "no-store"
    metrics = load_saved_evaluation_metrics()
    if metrics is None:
        raise HTTPException(
            status_code=503,
            detail=(
                "R2 evaluation metrics artifact not found. "
                "Run 'python -m app.verification.evaluator --write-report' to generate it."
            ),
        )
    return envelope(metrics)


@router.get("/verify/ocr/status")
def get_screenshot_ocr_status(
    request: Request,
    ocr_engine: OcrEngine = Depends(get_ocr_engine),
):
    app_settings = get_app_settings(request)
    prewarm = getattr(request.app.state, "ocr_prewarm", None)
    status = get_ocr_capability_status(ocr_engine, app_settings, prewarm_status=prewarm)
    payload = OcrCapabilityResponse(
        available=status.available,
        engine=status.engine,
        supported_formats=list(status.supported_formats),
        supported_languages=list(status.supported_languages),
        max_upload_bytes=status.max_upload_bytes,
        setup_hint=status.setup_hint,
        ocr_ready=status.ocr_ready,
        startup_prewarm_ms=status.startup_prewarm_ms,
        missing_languages=list(status.missing_languages),
    )
    return envelope(payload.model_dump(mode="json"))


@router.post("/verify/screenshot", dependencies=[Depends(enforce_verify_rate_limit)])
async def verify_scheme_screenshot(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    ocr_engine: OcrEngine = Depends(get_ocr_engine),
):
    """Verify text extracted from an uploaded PNG/JPEG/WebP screenshot."""
    response.headers["Cache-Control"] = "no-store"
    app_settings = get_app_settings(request)

    raw_content_type = request.headers.get("content-type", "")
    media_type = raw_content_type.split(";", 1)[0].strip().lower()
    if media_type == "image/jpg":
        media_type = "image/jpeg"

    image_bytes: bytes
    declared_ct: str | None = None
    filename: str | None = None
    language: VerificationLanguage = "en"
    scheme_slug: str | None = None

    if media_type == "application/json":
        try:
            body_json = await request.json()
        except Exception as exc:
            raise HTTPException(status_code=400, detail="Invalid JSON request body.") from exc
        if not isinstance(body_json, dict):
            raise HTTPException(status_code=422, detail="JSON body must be an object.")
        try:
            req_model = ScreenshotVerifyRequest.model_validate(body_json)
        except ValidationError as exc:
            raise RequestValidationError(exc.errors()) from exc
        image_bytes, declared_ct = _decode_base64_image(req_model.image_base64, req_model.content_type)
        filename = req_model.filename
        language = req_model.language
        scheme_slug = req_model.scheme_slug

    elif media_type in ALLOWED_IMAGE_MEDIA_TYPES:
        image_bytes = await request.body()
        declared_ct = media_type
        language = _validate_language(request.query_params.get("language"))
        raw_slug = (request.query_params.get("scheme_slug") or "").strip()
        scheme_slug = raw_slug or None

    elif media_type == "multipart/form-data":
        body = await request.body()
        image_bytes, declared_ct, filename, language, scheme_slug = _parse_multipart_screenshot(
            body,
            raw_content_type,
        )

    else:
        raise HTTPException(
            status_code=415,
            detail="Unsupported Content-Type. Use application/json (base64), multipart/form-data, or image/png|jpeg|webp.",
        )

    try:
        result = verify_screenshot_bytes(
            db,
            image_bytes,
            ocr_engine=ocr_engine,
            content_type=declared_ct,
            filename=filename,
            language=language,
            scheme_slug=scheme_slug,
            max_upload_bytes=app_settings.max_screenshot_upload_bytes,
        )
    except ImageValidationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    except OcrUnavailableError as exc:
        raise HTTPException(status_code=503, detail=f"{exc} {exc.setup_hint}") from exc
    except OcrExtractionError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except SchemeNotFoundError as exc:
        raise HTTPException(
            status_code=404,
            detail=f"Scheme '{scheme_slug}' not found",
        ) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    return envelope(result.model_dump(mode="json"))


@router.post("/verify/telegram/webhook", dependencies=[Depends(enforce_verify_rate_limit)])
async def verify_telegram_bot_webhook(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    ocr_engine: OcrEngine = Depends(get_ocr_engine),
):
    """Minimal token-protected Telegram webhook endpoint delegating to handle_telegram_update."""
    response.headers["Cache-Control"] = "no-store"
    app_settings = get_app_settings(request)

    if app_settings.telegram_bot_token is None or app_settings.telegram_webhook_secret is None:
        raise HTTPException(
            status_code=503,
            detail=(
                "Telegram webhook is not configured. Set TELEGRAM_BOT_TOKEN and "
                "TELEGRAM_WEBHOOK_SECRET in environment variables."
            ),
        )

    provided_secret = request.headers.get("x-telegram-bot-api-secret-token", "")
    expected_secret = app_settings.telegram_webhook_secret.get_secret_value()
    if not provided_secret or not hmac.compare_digest(provided_secret, expected_secret):
        raise HTTPException(status_code=403, detail="Invalid or missing Telegram webhook secret token.")

    try:
        payload = await request.json()
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=400, detail="Invalid JSON update payload.") from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Invalid JSON update payload.") from exc

    if not isinstance(payload, dict):
        raise HTTPException(status_code=422, detail="Telegram update payload must be a JSON object.")

    dedup: TelegramUpdateDeduplicator | None = getattr(request.app.state, "telegram_dedup", None)
    if dedup is not None and not dedup.mark_if_new(payload.get("update_id")):
        return envelope(
            {
                "platform": "telegram",
                "action": "help",
                "chat_id": None,
                "reply_to_message_id": None,
                "language": "en",
                "reply_text": "Duplicate update ignored.",
                "verdict": None,
                "risk_score": None,
                "confidence_level": None,
                "ocr_used": False,
                "outbound_delivery": "duplicate_ignored",
            }
        )

    bot_client: TelegramBotClient | None = None
    image_fetcher = None
    if app_settings.telegram_mode == "webhook" and app_settings.telegram_bot_token is not None:
        bot_client = TelegramBotClient(
            app_settings.telegram_bot_token,
            api_base_url=app_settings.telegram_api_base_url,
            timeout_seconds=max(10.0, app_settings.ocr_timeout_seconds),
            max_download_bytes=app_settings.max_screenshot_upload_bytes,
        )
        image_fetcher = bot_client.fetch_file_bytes

    try:
        reply = verify_telegram_webhook_update(
            db,
            payload,
            ocr_engine=ocr_engine,
            image_fetcher=image_fetcher,
            max_upload_bytes=app_settings.max_screenshot_upload_bytes,
        )
        if bot_client is not None and reply.chat_id is not None:
            try:
                bot_client.send_message(
                    reply.chat_id,
                    reply.reply_text,
                    reply_to_message_id=reply.reply_to_message_id,
                )
                reply = reply.model_copy(update={"outbound_delivery": "sent"})
            except TelegramApiError:
                reply = reply.model_copy(update={"outbound_delivery": "delivery_failed"})
    finally:
        if bot_client is not None:
            bot_client.close()
    return envelope(reply.model_dump(mode="json"))
