from __future__ import annotations

import os
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Centralised app configuration, loaded from environment variables / .env.

    Never put real secrets in source control: backend/.env is git-ignored,
    only backend/.env.example is committed.

    The env file path can be overridden with the ENV_FILE environment
    variable (e.g. ENV_FILE=.env.demo), so a second instance of this same
    codebase (see deploy/demo-setup.md) can point at a different database
    without duplicating or patching any code.
    """

    model_config = SettingsConfigDict(
        env_file=os.environ.get("ENV_FILE", ".env"), env_file_encoding="utf-8", extra="ignore"
    )

    # --- Database (param_store) ---
    db_host: str = "127.0.0.1"
    db_port: int = 3306
    db_user: str = "webapp_svc"
    db_password: str = ""
    db_name: str = "param_store"

    # --- Auth ---
    jwt_secret: str = "change-me-in-.env"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 20
    refresh_token_expire_days: int = 14
    cookie_secure: bool = True  # only set false for plain-http local dev
    cookie_domain: str | None = None

    # --- Misc ---
    environment: str = "development"

    @property
    def database_url(self) -> str:
        return (
            f"mysql+pymysql://{self.db_user}:{self.db_password}"
            f"@{self.db_host}:{self.db_port}/{self.db_name}?charset=utf8mb4"
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
