from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import admin, assistant, auth, categories, citizen, eligibility, fraud_alerts, health, schemes, verify
from app.core.config import Settings, settings
from app.core.database import get_session_factory
from app.core.errors import register_error_handlers
from app.security import (
    InMemoryRateLimiter,
    RequestSizeLimitMiddleware,
    SecurityHeadersMiddleware,
    SensitiveDataLogFilter,
)
from app.verification import (
    TelegramPollingRunner,
    TelegramUpdateDeduplicator,
    prewarm_ocr_engine,
    resolve_ocr_engine,
    shutdown_windows_ocr_worker,
)

logger = logging.getLogger(__name__)


def create_app(app_settings: Settings = settings) -> FastAPI:
    app_logger = logging.getLogger("app")
    if not any(isinstance(flt, SensitiveDataLogFilter) for flt in app_logger.filters):
        app_logger.addFilter(SensitiveDataLogFilter())

    @asynccontextmanager
    async def lifespan(app_instance: FastAPI):
        app_instance.state.ocr_prewarm = None
        poller: TelegramPollingRunner | None = None

        if app_settings.ocr_prewarm_on_startup:
            prewarm = prewarm_ocr_engine(app_settings)
            app_instance.state.ocr_prewarm = prewarm
            logger.info(
                "OCR prewarm finished: ready=%s engine=%s langs=%s startup_ms=%.1f",
                prewarm.ready,
                prewarm.engine_name,
                ",".join(prewarm.supported_languages),
                prewarm.startup_ms,
            )

        if app_settings.telegram_mode == "polling" and app_settings.telegram_bot_token is None:
            logger.warning(
                "TELEGRAM_MODE=polling is set, but TELEGRAM_BOT_TOKEN is missing. "
                "Add TELEGRAM_BOT_TOKEN to backend/.env or environment variables to enable Telegram replies."
            )
        elif app_settings.telegram_mode == "disabled" and app_settings.telegram_bot_token is not None:
            logger.info(
                "TELEGRAM_BOT_TOKEN is configured, but TELEGRAM_MODE=disabled. "
                "Set TELEGRAM_MODE=polling (local) or TELEGRAM_MODE=webhook (public HTTPS) to handle Telegram updates."
            )
        elif app_settings.telegram_mode == "polling" and app_settings.telegram_bot_token is not None:
            try:
                session_factory = get_session_factory()
                if session_factory is None:
                    logger.warning("Telegram polling worker skipped: DATABASE_URL is not configured.")
                else:
                    ocr_engine = resolve_ocr_engine(app_settings)
                    poller = TelegramPollingRunner(
                        session_factory,
                        app_settings,
                        ocr_engine,
                        deduplicator=app_instance.state.telegram_dedup,
                    )
                    poller.start()
                    app_instance.state.telegram_poller = poller
            except Exception as exc:
                logger.warning("Failed to start Telegram polling worker (%s).", type(exc).__name__)

        try:
            yield
        finally:
            if poller is not None:
                poller.stop(timeout=5.0)
                app_instance.state.telegram_poller = None
            shutdown_windows_ocr_worker()

    app = FastAPI(title="SchemeProof AI API", version="0.1.0", lifespan=lifespan)
    app.state.settings = app_settings
    app.state.rate_limiter = InMemoryRateLimiter()
    app.state.telegram_dedup = TelegramUpdateDeduplicator()
    app.state.telegram_poller = None
    app.state.ocr_prewarm = None
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(
        RequestSizeLimitMiddleware,
        max_body_bytes=app_settings.max_request_body_bytes,
        route_limits={
            "/api/v1/verify/screenshot": int(app_settings.max_screenshot_upload_bytes * 1.4) + 16384,
        },
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=app_settings.cors_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH"],
        allow_headers=["Content-Type", "Authorization"],
    )
    register_error_handlers(app)
    app.include_router(health.router, prefix="/api/v1")
    app.include_router(auth.router, prefix="/api/v1")
    app.include_router(citizen.router, prefix="/api/v1")
    app.include_router(admin.router, prefix="/api/v1")
    app.include_router(categories.router, prefix="/api/v1")
    app.include_router(schemes.router, prefix="/api/v1")
    app.include_router(eligibility.router, prefix="/api/v1")
    app.include_router(assistant.router, prefix="/api/v1")
    app.include_router(verify.router, prefix="/api/v1")
    app.include_router(fraud_alerts.router, prefix="/api/v1")
    return app


app = create_app()
