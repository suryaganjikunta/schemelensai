from typing import Annotated, Literal
from urllib.parse import urlparse

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings, read from environment variables or a local `.env` file."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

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

    @field_validator("ai_model", "ai_base_url", mode="before")
    @classmethod
    def normalize_optional_strings(cls, value: object) -> object:
        if isinstance(value, str):
            cleaned = value.strip()
            return cleaned if cleaned else None
        return value

    @field_validator("ai_api_key", mode="before")
    @classmethod
    def normalize_ai_api_key(cls, value: object) -> object:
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
        if self.ai_base_url is not None:
            normalized = self.ai_base_url.rstrip("/")
            parsed = urlparse(normalized)
            if parsed.scheme not in {"http", "https"} or not parsed.netloc:
                raise ValueError("AI_BASE_URL must be a valid http(s) URL")
            self.ai_base_url = normalized
        return self


settings = Settings()
