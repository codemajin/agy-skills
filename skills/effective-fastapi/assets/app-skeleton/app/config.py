from functools import lru_cache
from typing import Annotated

from fastapi import Depends
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configuration loaded from environment variables (and .env). Never hardcode secrets."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "Example API"
    database_url: str = "sqlite:///./app.db"
    openapi_url: str | None = "/openapi.json"
    cors_origins: list[str] = []
    max_body_size: int = 1024 * 1024  # 1 MiB; adjust or offload if handling large uploads (Item 40)


@lru_cache
def get_settings() -> Settings:
    # Provide via dependency rather than a global instance so tests can use dependency_overrides (Item 7)
    return Settings()


SettingsDep = Annotated[Settings, Depends(get_settings)]
