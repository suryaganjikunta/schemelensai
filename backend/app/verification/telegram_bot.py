"""Standalone CLI for inspecting and running the SchemeProof AI Telegram polling bot.

Usage (from `backend/`):
    python -m app.verification.telegram_bot --check-only
    python -m app.verification.telegram_bot

Secrets (`TELEGRAM_BOT_TOKEN`) are read exclusively from environment variables or `backend/.env`
and are never printed or logged.
"""

from __future__ import annotations

import argparse
import logging
import sys
import time
from collections.abc import Sequence
from pathlib import Path
from urllib.parse import urlparse

import httpx
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.core.database import create_configured_engine, get_session_factory
from app.verification.ocr_pipeline import (
    prewarm_ocr_engine,
    resolve_ocr_engine,
    shutdown_windows_ocr_worker,
)
from app.verification.telegram_client import (
    TelegramApiError,
    TelegramBotClient,
    TelegramPollingRunner,
)

logger = logging.getLogger(__name__)
_BACKEND_DIR = Path(__file__).resolve().parents[2]


def _resolve_session_factory(app_settings: Settings) -> tuple[sessionmaker[Session], object | None]:
    """Return a SQLAlchemy session factory using DATABASE_URL or dev local SQLite fallback."""
    configured = get_session_factory()
    if configured is not None:
        return configured, None

    if app_settings.app_env == "production":
        raise RuntimeError("DATABASE_URL must be configured when APP_ENV=production.")

    local_db = _BACKEND_DIR / ".local_dev.db"
    if not local_db.exists():
        raise RuntimeError(
            f"Local SQLite database not found at {local_db}. "
            "Run `python -m app.db.bootstrap_sqlite` or set DATABASE_URL."
        )

    db_url = f"sqlite+pysqlite:///{local_db.resolve().as_posix()}"
    engine = create_configured_engine(db_url, app_env=app_settings.app_env)
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False), engine


def _safe_webhook_summary(info: dict[str, object]) -> str:
    raw_url = str(info.get("url") or "").strip()
    pending = info.get("pending_update_count", 0)
    if not raw_url:
        return f"not set (pending_updates={pending})"
    parsed = urlparse(raw_url)
    host = parsed.netloc or "configured"
    return f"active ({parsed.scheme}://{host}, pending_updates={pending})"


def run_cli(
    argv: Sequence[str] | None = None,
    *,
    app_settings: Settings | None = None,
    transport: httpx.BaseTransport | None = None,
) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m app.verification.telegram_bot",
        description="Check status or run long-polling for the SchemeProof AI Telegram bot.",
    )
    parser.add_argument(
        "--check-only",
        action="store_true",
        help="Verify bot token via getMe and inspect getWebhookInfo, then exit.",
    )
    args = parser.parse_args(list(argv) if argv is not None else None)

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    cfg = app_settings if app_settings is not None else Settings()
    if cfg.telegram_bot_token is None:
        print(
            "ERROR: TELEGRAM_BOT_TOKEN is not configured.\n"
            "Add these lines to backend/.env (gitignored) or set them in your PowerShell environment:\n"
            "  TELEGRAM_MODE=polling\n"
            "  TELEGRAM_BOT_TOKEN=<your-botfather-token>\n"
            "Then re-run: python -m app.verification.telegram_bot",
            file=sys.stderr,
        )
        return 2

    client = TelegramBotClient(
        cfg.telegram_bot_token,
        api_base_url=cfg.telegram_api_base_url,
        timeout_seconds=max(10.0, cfg.ocr_timeout_seconds),
        max_download_bytes=cfg.max_screenshot_upload_bytes,
        transport=transport,
    )

    try:
        if args.check_only:
            me = client.get_me()
            info = client.get_webhook_info()
            username = str(me.get("username") or "unknown")
            print(f"Bot verified: @{username} (id={me.get('id', 'unknown')})")
            print(f"Webhook: {_safe_webhook_summary(info)}")
            if info.get("url"):
                print(
                    "Note: An active webhook conflicts with polling (HTTP 409). "
                    "Running without --check-only calls deleteWebhook(drop_pending_updates=False) automatically."
                )
            return 0

        if cfg.telegram_mode == "webhook":
            print(
                "ERROR: TELEGRAM_MODE is set to 'webhook'. Polling cannot run alongside an active webhook.\n"
                "Set TELEGRAM_MODE=polling to run long-polling locally.",
                file=sys.stderr,
            )
            return 2

        session_factory, owned_engine = _resolve_session_factory(cfg)
        try:
            if cfg.ocr_prewarm_on_startup:
                prewarm = prewarm_ocr_engine(cfg)
                logger.info(
                    "OCR prewarm finished: ready=%s engine=%s startup_ms=%.1f",
                    prewarm.ready,
                    prewarm.engine_name,
                    prewarm.startup_ms,
                )
            ocr_engine = resolve_ocr_engine(cfg)
            runner = TelegramPollingRunner(
                session_factory,
                cfg,
                ocr_engine,
                client=client,
            )
            runner.start()
            print("SchemeProof AI Telegram bot polling started. Press Ctrl+C to stop.")
            try:
                while runner.is_running:
                    time.sleep(0.5)
            except KeyboardInterrupt:
                print("\nStopping Telegram bot polling...")
            finally:
                runner.stop(timeout=5.0)
            return 0
        finally:
            shutdown_windows_ocr_worker()
            if owned_engine is not None:
                dispose = getattr(owned_engine, "dispose", None)
                if callable(dispose):
                    dispose()
    except TelegramApiError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    except RuntimeError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    finally:
        client.close()


def main() -> int:
    return run_cli()


if __name__ == "__main__":
    raise SystemExit(main())
