from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import assistant, categories, eligibility, health, schemes, verify
from app.core.config import Settings, settings
from app.core.errors import register_error_handlers


def create_app(app_settings: Settings = settings) -> FastAPI:
    app = FastAPI(title="SchemeProof AI API", version="0.1.0")
    app.state.settings = app_settings
    app.add_middleware(
        CORSMiddleware,
        allow_origins=app_settings.cors_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )
    register_error_handlers(app)
    app.include_router(health.router, prefix="/api/v1")
    app.include_router(categories.router, prefix="/api/v1")
    app.include_router(schemes.router, prefix="/api/v1")
    app.include_router(eligibility.router, prefix="/api/v1")
    app.include_router(assistant.router, prefix="/api/v1")
    app.include_router(verify.router, prefix="/api/v1")
    return app


app = create_app()
