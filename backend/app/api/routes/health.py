from fastapi import APIRouter, Request, Response

from app.core import database
from app.core.responses import envelope

router = APIRouter()


@router.get("/health")
def health(request: Request, response: Response):
    up = database.database_is_up()
    if not up:
        response.status_code = 503
    prewarm = getattr(request.app.state, "ocr_prewarm", None)
    payload: dict[str, object] = {"api": "up", "database": "up" if up else "down"}
    if prewarm is not None:
        payload["ocr_ready"] = prewarm.ready
        payload["ocr_engine"] = prewarm.engine_name
        payload["ocr_startup_ms"] = prewarm.startup_ms
    return envelope(payload, success=up)


@router.get("/ready")
def readiness(request: Request, response: Response):
    """Strict readiness probe requiring database connectivity and prewarmed OCR (unless disabled)."""
    app_settings = getattr(request.app.state, "settings", None)
    db_up = database.database_is_up()
    ocr_mode = getattr(app_settings, "ocr_engine", "auto") if app_settings is not None else "auto"
    prewarm_enabled = getattr(app_settings, "ocr_prewarm_on_startup", True) if app_settings is not None else True
    prewarm = getattr(request.app.state, "ocr_prewarm", None)

    if ocr_mode == "disabled" or not prewarm_enabled:
        ocr_ready = True
        ocr_engine_name = "disabled" if ocr_mode == "disabled" else "lazy"
        startup_ms = None
    elif prewarm is not None:
        ocr_ready = bool(prewarm.ready)
        ocr_engine_name = prewarm.engine_name
        startup_ms = prewarm.startup_ms
    else:
        ocr_ready = False
        ocr_engine_name = "uninitialized"
        startup_ms = None

    ready = db_up and ocr_ready
    if not ready:
        response.status_code = 503

    poller = getattr(request.app.state, "telegram_poller", None)
    return envelope(
        {
            "ready": ready,
            "database": "up" if db_up else "down",
            "ocr_ready": ocr_ready,
            "ocr_engine": ocr_engine_name,
            "ocr_startup_ms": startup_ms,
            "telegram_mode": getattr(app_settings, "telegram_mode", "disabled"),
            "telegram_polling_active": bool(poller is not None and poller.is_running),
        },
        success=ready,
    )
