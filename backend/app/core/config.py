from typing import Annotated, Literal

from pydantic import SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings, read from environment variables or a local `.env` file."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: Literal["development", "production"] = "development"
    # No default: credentials must come from the environment, never from source code.
    database_url: SecretStr | None = None
    # Comma-separated list in the environment, e.g. "http://localhost:3000,https://app.example.com".
    cors_origins: Annotated[list[str], NoDecode] = ["http://localhost:3000"]

    @field_validator("cors_origins", mode="before")
    @classmethod
    def split_cors_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [origin.strip().rstrip("/") for origin in value.split(",") if origin.strip()]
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


settings = Settings()
