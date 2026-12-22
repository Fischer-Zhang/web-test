from __future__ import annotations

import os
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict

# The JWT_SECRET shipped in .env.example and used when nothing is configured.
# It sits in this public repo, so anyone who knows it can sign their own
# admin login tokens -- see Settings.check_safe_to_serve().
DEFAULT_JWT_SECRET = "change-me-in-.env"
# HS256 wants a key at least as long as its 256-bit hash output (RFC 7518
# section 3.2); PyJWT warns about anything shorter too.
MIN_JWT_SECRET_BYTES = 32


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
    jwt_secret: str = DEFAULT_JWT_SECRET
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

    def check_safe_to_serve(self) -> None:
        """Refuse to run the web app with a JWT_SECRET that anyone could know.

        Called from app.main.create_app(), i.e. only when the web backend
        itself starts -- not from get_settings(), which alembic and the CLI
        scripts also use and which have no business being blocked by a JWT
        setting they never touch.

        Keyed on cookie_secure because that is what separates a deployment
        (served over HTTPS, the default) from plain-http local dev
        (COOKIE_SECURE=false, as in .env.example). The error never includes
        the secret itself: it ends up in the service's log file.
        """
        if not self.cookie_secure:
            return
        secret_bytes = len(self.jwt_secret.encode("utf-8"))
        if self.jwt_secret == DEFAULT_JWT_SECRET:
            problem = "目前是範本預設值（repo 裡公開的字串）"
        elif secret_bytes < MIN_JWT_SECRET_BYTES:
            problem = f"目前只有 {secret_bytes} 個位元組，至少要 {MIN_JWT_SECRET_BYTES} 個"
        else:
            return
        raise RuntimeError(
            f"JWT_SECRET 不安全，後端拒絕啟動：{problem}。\n"
            "COOKIE_SECURE=true（正式／demo 環境）時，JWT_SECRET 必須是自己產生的隨機值，"
            "否則任何人都能自己簽出管理員的登入憑證。\n"
            "請在 .env（或 ENV_FILE 指向的檔案，例如 .env.demo）裡設定，產生方式：\n"
            '  python -c "import secrets; print(secrets.token_urlsafe(48))"\n'
            "換掉密鑰後，所有人的登入會失效，需要重新登入。"
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
