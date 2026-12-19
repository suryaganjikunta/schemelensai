"""Production-ready Telegram Bot API client, update deduplicator, and long-polling runner (R1).

Supports both local hackathon demos (`TELEGRAM_MODE=polling`, zero public HTTPS required) and
public deployments (`TELEGRAM_MODE=webhook`). Credentials remain strictly in SecretStr/env vars
and are never printed or included in exception messages or logs.
"""

from __future__ import annotations

import logging
import mimetypes
import threading
import time
from collections import deque
from collections.abc import Callable
from typing import Any

import httpx
from pydantic import SecretStr
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.verification.bot_adapters import BotVerificationReply, handle_telegram_update
from app.verification.ocr_pipeline import DEFAULT_MAX_SCREENSHOT_BYTES, OcrEngine

logger = logging.getLogger(__name__)

_MAX_TELEGRAM_TEXT = 4096


class TelegramApiError(RuntimeError):
    """Safe Telegram API error carrying HTTP status without ever exposing bot tokens."""

    def __init__(self, message: str, *, status_code: int | None = None, retry_after: float | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.retry_after = retry_after


class TelegramUpdateDeduplicator:
    """Thread-safe bounded deduplicator preventing duplicate Telegram update processing."""

    def __init__(self, *, max_entries: int = 2048) -> None:
        self._max_entries = max(64, max_entries)
        self._lock = threading.Lock()
        self._seen: set[int] = set()
        self._order: deque[int] = deque()

    def mark_if_new(self, update_id: Any) -> bool:
        """Return True if update_id is unseen (and record it); False if already processed."""
        if not isinstance(update_id, int) or isinstance(update_id, bool):
            return True
        with self._lock:
            if update_id in self._seen:
                return False
            self._seen.add(update_id)
            self._order.append(update_id)
            while len(self._order) > self._max_entries:
                oldest = self._order.popleft()
                self._seen.discard(oldest)
            return True


def _infer_image_mime(file_path: str) -> str | None:
    lower = file_path.lower()
    if lower.endswith(".png"):
        return "image/png"
    if lower.endswith(".jpg") or lower.endswith(".jpeg"):
        return "image/jpeg"
    if lower.endswith(".webp"):
        return "image/webp"
    guessed, _ = mimetypes.guess_type(file_path)
    return guessed


def _scrub_secret(text: str, secret: str) -> str:
    if secret and secret in text:
        return text.replace(secret, "[REDACTED_TOKEN]")
    return text


class TelegramBotClient:
    """Synchronous httpx-backed Telegram Bot API client with retries and bounded media downloads."""

    def __init__(
        self,
        bot_token: SecretStr,
        *,
        api_base_url: str = "https://api.telegram.org",
        timeout_seconds: float = 15.0,
        max_download_bytes: int = DEFAULT_MAX_SCREENSHOT_BYTES,
        max_retries: int = 2,
        sleep_fn: Callable[[float], None] = time.sleep,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._token = bot_token.get_secret_value().strip()
        if not self._token:
            raise ValueError("TELEGRAM_BOT_TOKEN cannot be empty.")
        self._base_url = api_base_url.rstrip("/")
        self._timeout_seconds = timeout_seconds
        self._max_download_bytes = max_download_bytes
        self._max_retries = max(0, max_retries)
        self._sleep = sleep_fn
        self._client = httpx.Client(
            timeout=httpx.Timeout(timeout_seconds),
            transport=transport,
        )
        # Prevent httpx from logging full /bot<TOKEN>/... request URLs at INFO level.
        logging.getLogger("httpx").setLevel(logging.WARNING)
        logging.getLogger("httpcore").setLevel(logging.WARNING)

    def close(self) -> None:
        self._client.close()

    def _bot_url(self, method: str) -> str:
        return f"{self._base_url}/bot{self._token}/{method}"

    def _file_url(self, file_path: str) -> str:
        return f"{self._base_url}/file/bot{self._token}/{file_path.lstrip('/')}"

    def _request_json(
        self,
        method: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
        timeout_seconds: float | None = None,
    ) -> Any:
        url = self._bot_url(method)
        req_timeout = timeout_seconds or self._timeout_seconds

        for attempt in range(self._max_retries + 1):
            try:
                if json_body is not None:
                    resp = self._client.post(url, json=json_body, timeout=req_timeout)
                else:
                    resp = self._client.get(url, params=params, timeout=req_timeout)
            except httpx.TimeoutException as exc:
                if attempt < self._max_retries:
                    self._sleep(min(2.0 * (attempt + 1), 5.0))
                    continue
                raise TelegramApiError(f"Telegram API '{method}' timed out.") from exc
            except httpx.HTTPError as exc:
                safe_msg = _scrub_secret(type(exc).__name__, self._token)
                if attempt < self._max_retries:
                    self._sleep(min(2.0 * (attempt + 1), 5.0))
                    continue
                raise TelegramApiError(f"Telegram API '{method}' transport error ({safe_msg}).") from exc

            if resp.status_code == 429:
                retry_after: float | None = None
                try:
                    body = resp.json()
                    if isinstance(body, dict) and isinstance(body.get("parameters"), dict):
                        raw_ra = body["parameters"].get("retry_after")
                        if isinstance(raw_ra, (int, float)):
                            retry_after = float(raw_ra)
                except ValueError:
                    pass
                header_ra = resp.headers.get("retry-after")
                if retry_after is None and header_ra:
                    try:
                        retry_after = float(header_ra)
                    except ValueError:
                        pass
                wait_s = min(max(retry_after or 1.0, 0.1), 30.0)
                if attempt < self._max_retries:
                    self._sleep(wait_s)
                    continue
                raise TelegramApiError(
                    f"Telegram API '{method}' rate limited (HTTP 429).",
                    status_code=429,
                    retry_after=retry_after,
                )

            if resp.status_code >= 500:
                if attempt < self._max_retries:
                    self._sleep(min(1.5 * (attempt + 1), 5.0))
                    continue
                raise TelegramApiError(
                    f"Telegram API '{method}' returned HTTP {resp.status_code}.",
                    status_code=resp.status_code,
                )

            if resp.status_code >= 400:
                detail = ""
                try:
                    err_body = resp.json()
                    if isinstance(err_body, dict) and err_body.get("description"):
                        safe_desc = _scrub_secret(str(err_body["description"]), self._token)
                        detail = f" ({safe_desc})"
                except ValueError:
                    pass
                raise TelegramApiError(
                    f"Telegram API '{method}' rejected request with HTTP {resp.status_code}{detail}.",
                    status_code=resp.status_code,
                )

            try:
                payload = resp.json()
            except ValueError as exc:
                raise TelegramApiError(f"Telegram API '{method}' returned invalid JSON.") from exc

            if not isinstance(payload, dict) or not payload.get("ok"):
                desc = _scrub_secret(str(payload.get("description", "API error")), self._token) if isinstance(payload, dict) else "API error"
                raise TelegramApiError(f"Telegram API '{method}' error: {desc}")

            return payload.get("result")

        raise TelegramApiError(f"Telegram API '{method}' failed after retries.")

    def get_me(self) -> dict[str, Any]:
        result = self._request_json("getMe")
        if not isinstance(result, dict):
            raise TelegramApiError("Telegram getMe returned unexpected payload.")
        return result

    def get_webhook_info(self) -> dict[str, Any]:
        result = self._request_json("getWebhookInfo")
        if not isinstance(result, dict):
            raise TelegramApiError("Telegram getWebhookInfo returned unexpected payload.")
        return result

    def delete_webhook(self, *, drop_pending_updates: bool = False) -> bool:
        result = self._request_json(
            "deleteWebhook",
            json_body={"drop_pending_updates": drop_pending_updates},
        )
        return bool(result)

    def get_updates(self, *, offset: int | None = None, timeout_seconds: int = 20) -> list[dict[str, Any]]:
        params: dict[str, Any] = {"timeout": timeout_seconds}
        if offset is not None:
            params["offset"] = offset
        result = self._request_json("getUpdates", params=params, timeout_seconds=float(timeout_seconds) + 10.0)
        if not isinstance(result, list):
            return []
        return [item for item in result if isinstance(item, dict)]

    def fetch_file_bytes(self, file_id: str) -> tuple[bytes, str | None]:
        info = self._request_json("getFile", params={"file_id": file_id})
        if not isinstance(info, dict):
            raise TelegramApiError("Telegram getFile returned unexpected payload.")
        file_path = info.get("file_path")
        if not isinstance(file_path, str) or not file_path.strip():
            raise TelegramApiError("Telegram getFile response missing file_path.")
        declared_size = info.get("file_size")
        if isinstance(declared_size, int) and declared_size > self._max_download_bytes:
            raise TelegramApiError(
                f"Telegram media file ({declared_size} bytes) exceeds maximum allowed {self._max_download_bytes} bytes."
            )

        url = self._file_url(file_path)
        chunks: list[bytes] = []
        total = 0
        try:
            with self._client.stream("GET", url, timeout=self._timeout_seconds) as resp:
                if resp.status_code >= 400:
                    raise TelegramApiError(
                        f"Telegram file download failed with HTTP {resp.status_code}.",
                        status_code=resp.status_code,
                    )
                for chunk in resp.iter_bytes():
                    total += len(chunk)
                    if total > self._max_download_bytes:
                        raise TelegramApiError(
                            f"Telegram media file exceeds maximum allowed {self._max_download_bytes} bytes."
                        )
                    chunks.append(chunk)
        except httpx.HTTPError as exc:
            raise TelegramApiError("Telegram file download failed.") from exc

        return b"".join(chunks), _infer_image_mime(file_path)

    def send_message(
        self,
        chat_id: str | int,
        text: str,
        *,
        reply_to_message_id: str | int | None = None,
    ) -> dict[str, Any]:
        safe_text = text[:_MAX_TELEGRAM_TEXT]
        body: dict[str, Any] = {
            "chat_id": chat_id,
            "text": safe_text,
            "disable_web_page_preview": True,
        }
        if reply_to_message_id is not None:
            try:
                body["reply_to_message_id"] = int(reply_to_message_id)
            except (TypeError, ValueError):
                pass
        result = self._request_json("sendMessage", json_body=body)
        return result if isinstance(result, dict) else {}


class TelegramPollingRunner:
    """Background long-polling worker for local Telegram Bot API verification without HTTPS hosting."""

    def __init__(
        self,
        session_factory: Callable[[], Session] | sessionmaker[Session],
        app_settings: Settings,
        ocr_engine: OcrEngine,
        *,
        deduplicator: TelegramUpdateDeduplicator | None = None,
        client: TelegramBotClient | None = None,
    ) -> None:
        self._session_factory = session_factory
        self._settings = app_settings
        self._ocr_engine = ocr_engine
        self._dedup = deduplicator or TelegramUpdateDeduplicator()
        self._owns_client = client is None
        if client is not None:
            self._client = client
        else:
            if app_settings.telegram_bot_token is None:
                raise ValueError("TELEGRAM_BOT_TOKEN is required for Telegram polling mode.")
            self._client = TelegramBotClient(
                app_settings.telegram_bot_token,
                api_base_url=app_settings.telegram_api_base_url,
                timeout_seconds=max(10.0, app_settings.ocr_timeout_seconds),
                max_download_bytes=app_settings.max_screenshot_upload_bytes,
            )
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._offset: int | None = None
        self.processed_count = 0
        self.error_count = 0

    @property
    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def process_single_update(self, update: dict[str, Any]) -> BotVerificationReply | None:
        """Process one Telegram update safely with deduplication, OCR, and outbound reply."""
        update_id = update.get("update_id")
        if isinstance(update_id, int) and not isinstance(update_id, bool):
            self._offset = max(self._offset or 0, update_id + 1)
        if not self._dedup.mark_if_new(update_id):
            logger.debug("Skipping duplicate Telegram update_id=%s", update_id)
            return None

        with self._session_factory() as session:
            reply = handle_telegram_update(
                session,
                update,
                ocr_engine=self._ocr_engine,
                image_fetcher=self._client.fetch_file_bytes,
                max_upload_bytes=self._settings.max_screenshot_upload_bytes,
            )

        if reply.chat_id is not None:
            try:
                self._client.send_message(
                    reply.chat_id,
                    reply.reply_text,
                    reply_to_message_id=reply.reply_to_message_id,
                )
            except TelegramApiError as exc:
                self.error_count += 1
                logger.warning("Telegram sendMessage failed: %s", exc)
        self.processed_count += 1
        return reply

    def poll_once(self, *, timeout_seconds: int | None = None) -> int:
        """Execute a single getUpdates batch and process unseen updates."""
        poll_timeout = timeout_seconds if timeout_seconds is not None else self._settings.telegram_poll_timeout_seconds
        updates = self._client.get_updates(offset=self._offset, timeout_seconds=poll_timeout)
        handled = 0
        for upd in updates:
            if self._stop_event.is_set():
                break
            if self.process_single_update(upd) is not None:
                handled += 1
        return handled

    def prepare_polling(self) -> dict[str, Any]:
        """Verify bot identity via getMe and clear any conflicting webhook without dropping pending updates."""
        me = self._client.get_me()
        username = str(me.get("username") or "").strip() or "unknown"
        deleted = self._client.delete_webhook(drop_pending_updates=False)
        logger.info(
            "Telegram bot verified: @%s (deleteWebhook=%s, drop_pending_updates=False).",
            username,
            deleted,
        )
        return me

    def _run_loop(self) -> None:
        backoff = self._settings.telegram_poll_interval_seconds
        try:
            self.prepare_polling()
        except TelegramApiError as exc:
            self.error_count += 1
            logger.warning("Telegram startup check failed: %s (continuing to poll loop).", exc)
        logger.info("Telegram long-polling worker started (timeout=%ss).", self._settings.telegram_poll_timeout_seconds)
        while not self._stop_event.is_set():
            try:
                self.poll_once()
                backoff = self._settings.telegram_poll_interval_seconds
            except TelegramApiError as exc:
                self.error_count += 1
                if exc.status_code == 409:
                    wait_s = max(backoff, 5.0)
                    logger.warning(
                        "Telegram polling conflict (HTTP 409): another polling instance or an active webhook is "
                        "receiving updates for this bot. Stop duplicate processes or clear the webhook. (%s; retrying in %.1fs)",
                        exc,
                        wait_s,
                    )
                else:
                    wait_s = exc.retry_after if exc.retry_after is not None else backoff
                    logger.warning("Telegram polling error: %s (retrying in %.1fs)", exc, wait_s)
                self._stop_event.wait(min(wait_s, 30.0))
                backoff = min(backoff * 2.0, 30.0)
            except Exception as exc:  # pragma: no cover - defensive loop guard
                self.error_count += 1
                logger.warning("Unexpected Telegram polling error (%s); retrying.", type(exc).__name__)
                self._stop_event.wait(min(backoff, 30.0))
                backoff = min(backoff * 2.0, 30.0)
        logger.info("Telegram long-polling worker stopped.")

    def start(self) -> None:
        if self.is_running:
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run_loop, daemon=True, name="schemeproof-telegram-poller")
        self._thread.start()

    def stop(self, timeout: float = 5.0) -> None:
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=timeout)
            self._thread = None
        if self._owns_client:
            self._client.close()
