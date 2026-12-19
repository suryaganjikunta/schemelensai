import ipaddress
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import urlparse

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

_BACKEND_DIR = Path(__file__).resolve().parents[2]


def is_safe_external_url(raw_url: str, *, allow_private_hosts: bool = False) -> bool:
    """Validate http(s) URL and block SSRF targets (loopback, private, link-local, metadata) when strict."""
    parsed = urlparse(raw_url.strip())
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        return False
    if allow_private_hosts:
        return True
    host = parsed.hostname.strip().lower().rstrip(".")
    if host == "localhost" or host.endswith((".local", ".internal", ".localhost")):
        return False
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return True
    if (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    ):
        return False
    return True


class Settings(BaseSettings):
    """Application settings, read from environment variables or a local `.env` file."""

    model_config = SettingsConfigDict(
        env_file=(str(_BACKEND_DIR / ".env"), ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: Literal["development", "production"] = "development"
    # No default: credentials must come from the environment, never from source code.
    database_url: SecretStr | None = None
    # Comma-separated list in the environment, e.g. "http://localhost:3000,https://app.example.com".
    cors_origins: Annotated[list[str], NoDecode] = ["http://localhost:3000"]

    # Optional M6 AI Assistant configuration. Defaults strictly to grounded fallback (no external calls).
    ai_provider: Literal["fallback", "ollama", "openai_compatible", "gemini"] = "fallback"
    ai_model: str | None = None
    ai_base_url: str | None = None
    ai_api_key: SecretStr | None = None
    ai_timeout_seconds: float = Field(default=12.0, ge=1.0, le=60.0)

    # R4 Authentication, RBAC, and Rate-Limiting configuration.
    auth_secret_key: SecretStr | None = None
    auth_token_ttl_minutes: int = Field(default=60, ge=5, le=1440)
    auth_login_rate_limit: int = Field(default=5, ge=1, le=200)
    auth_rate_limit_window_seconds: int = Field(default=60, ge=10, le=3600)
    api_protected_rate_limit: int = Field(default=60, ge=5, le=1000)
    verify_rate_limit: int = Field(default=120, ge=5, le=2000)
    max_request_body_bytes: int = Field(default=65536, ge=4096, le=1048576)

    # Phase 4/R1 OCR Screenshot Verification & Telegram Bot configuration.
    ocr_engine: Literal["auto", "tesseract", "windows_ocr", "disabled"] = "auto"
    ocr_tesseract_cmd: str = "tesseract"
    ocr_tessdata_dir: str | None = None
    ocr_prewarm_on_startup: bool = True
    ocr_timeout_seconds: float = Field(default=15.0, ge=2.0, le=60.0)
    max_screenshot_upload_bytes: int = Field(default=5_242_880, ge=65_536, le=10_485_760)
    telegram_mode: Literal["disabled", "polling", "webhook"] = "disabled"
    telegram_bot_token: SecretStr | None = None
    telegram_webhook_secret: SecretStr | None = None
    telegram_poll_timeout_seconds: int = Field(default=20, ge=1, le=50)
    telegram_poll_interval_seconds: float = Field(default=1.0, ge=0.1, le=30.0)
    telegram_api_base_url: str = "https://api.telegram.org"

    @field_validator("cors_origins", mode="before")
    @classmethod
    def split_cors_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [origin.strip().rstrip("/") for origin in value.split(",") if origin.strip()]
        return value

    @field_validator("ai_provider", mode="before")
    @classmethod
    def normalize_ai_provider(cls, value: object) -> object:
        if isinstance(value, str):
            cleaned = value.strip().lower()
            return cleaned if cleaned else "fallback"
        return value

    @field_validator("ocr_engine", mode="before")
    @classmethod
    def normalize_ocr_engine(cls, value: object) -> object:
        if isinstance(value, str):
            cleaned = value.strip().lower()
            return cleaned if cleaned else "auto"
        return value

    @field_validator("ocr_tesseract_cmd", mode="before")
    @classmethod
    def normalize_ocr_tesseract_cmd(cls, value: object) -> object:
        if isinstance(value, str):
            cleaned = value.strip()
            return cleaned if cleaned else "tesseract"
        return value

    @field_validator("telegram_mode", mode="before")
    @classmethod
    def normalize_telegram_mode(cls, value: object) -> object:
        if isinstance(value, str):
            cleaned = value.strip().lower()
            return cleaned if cleaned else "disabled"
        return value

    @field_validator("ai_model", "ai_base_url", "ocr_tessdata_dir", mode="before")
    @classmethod
    def normalize_optional_strings(cls, value: object) -> object:
        if isinstance(value, str):
            cleaned = value.strip()
            return cleaned if cleaned else None
        return value

    @field_validator("ai_api_key", "auth_secret_key", "telegram_bot_token", "telegram_webhook_secret", mode="before")
    @classmethod
    def normalize_optional_secrets(cls, value: object) -> object:
        if isinstance(value, str):
            cleaned = value.strip()
            return cleaned if cleaned else None
        return value

    @model_validator(mode="after")
    def reject_wildcard_cors_in_production(self) -> "Settings":
        if self.app_env == "production" and "*" in self.cors_origins:
            raise ValueError("CORS_ORIGINS must list explicit origins in production, not '*'")
        return self

    @model_validator(mode="after")
    def reject_sqlite_in_production(self) -> "Settings":
        if self.app_env == "production" and self.database_url is not None:
            raw_url = self.database_url.get_secret_value().strip().lower()
            if raw_url.startswith("sqlite"):
                raise ValueError("SQLite DATABASE_URL is only permitted in development, not production")
        return self

    @model_validator(mode="after")
    def validate_ai_base_url(self) -> "Settings":
        allow_private = self.app_env != "production"
        if self.ai_base_url is not None:
            normalized = self.ai_base_url.rstrip("/")
            if not is_safe_external_url(normalized, allow_private_hosts=allow_private):
                raise ValueError(
                    "AI_BASE_URL must be a valid public http(s) URL in production (private/metadata hosts blocked)"
                )
            self.ai_base_url = normalized
        tg_base = self.telegram_api_base_url.strip().rstrip("/")
        if not is_safe_external_url(tg_base, allow_private_hosts=allow_private):
            raise ValueError(
                "TELEGRAM_API_BASE_URL must be a valid public http(s) URL in production (private/metadata hosts blocked)"
            )
        self.telegram_api_base_url = tg_base
        return self

    @model_validator(mode="after")
    def require_auth_secret_in_production(self) -> "Settings":
        if self.app_env == "production":
            if self.auth_secret_key is None or len(self.auth_secret_key.get_secret_value()) < 32:
                raise ValueError(
                    "AUTH_SECRET_KEY must be set to at least 32 characters when APP_ENV=production"
                )
        return self


settings = Settings()
