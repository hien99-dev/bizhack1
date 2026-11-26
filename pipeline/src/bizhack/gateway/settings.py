"""Provider credentials and endpoints, read from the environment (or an optional .env)."""

from __future__ import annotations

from functools import lru_cache

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """All fields optional; env var names are the upper-case field names (no prefix).

    Empty values (``KEY=`` as in .env.example) count as unset, so defaults still apply.
    """

    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore", env_ignore_empty=True
    )

    database_url: str | None = None
    openrouter_api_key: SecretStr | None = None
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    apify_token: SecretStr | None = None
    dataforseo_login: str | None = None
    dataforseo_password: SecretStr | None = None
    serper_api_key: SecretStr | None = None
    scrapecreators_api_key: SecretStr | None = None
    reoon_api_key: SecretStr | None = None
    google_api_key: SecretStr | None = None
    # Model id for the `compile` LLM route (substituted into routes.yaml as ${COMPILE_MODEL}).
    compile_model: str | None = None


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Process-wide settings instance."""
    return Settings()
