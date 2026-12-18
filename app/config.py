"""Application configuration loaded cleanly from environment variables and .env."""

from __future__ import annotations

import os
import secrets
from functools import lru_cache
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def _load_dotenv(env_path: Path) -> None:
    """Load key=value pairs from a local .env file without overriding OS env vars."""
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        os.environ.setdefault(key, value)


def normalize_database_url(raw_url: str) -> str:
    """Normalize Render/Heroku postgres:// URLs for SQLAlchemy 2.x + psycopg v3."""
    url = (raw_url or "").strip()
    if url.startswith("postgres://"):
        return "postgresql+psycopg://" + url[len("postgres://") :]
    if url.startswith("postgresql://") and "+psycopg" not in url and "+psycopg2" not in url:
        return "postgresql+psycopg://" + url[len("postgresql://") :]
    return url


_load_dotenv(BASE_DIR / ".env")


class Settings:
    """Centralized runtime settings."""

    def __init__(self) -> None:
        self.app_name: str = os.getenv("APP_NAME", "Baripada Car Spa")
        self.app_env: str = os.getenv("APP_ENV", "development").lower()
        # Never permit debug mode in production regardless of DEBUG env var.
        self.debug: bool = (
            False
            if self.app_env == "production"
            else os.getenv("DEBUG", "false").lower() == "true"
        )
        self.host: str = os.getenv("HOST", "0.0.0.0")
        self.port: int = int(os.getenv("PORT", "8000"))

        default_sqlite = f"sqlite:///{BASE_DIR / 'data' / 'baripada_car_spa.db'}"
        self.database_url: str = normalize_database_url(
            os.getenv("DATABASE_URL", default_sqlite)
        )

        env_secret = os.getenv("SECRET_KEY", "").strip()
        if not env_secret or env_secret == "change-me-to-a-long-random-secret-key-before-production":
            if self.app_env == "production":
                raise RuntimeError("SECRET_KEY must be set in environment for production.")
            secret_file = BASE_DIR / "data" / ".dev_secret"
            secret_file.parent.mkdir(parents=True, exist_ok=True)
            if secret_file.exists():
                env_secret = secret_file.read_text(encoding="utf-8").strip()
            else:
                env_secret = secrets.token_hex(32)
                secret_file.write_text(env_secret, encoding="utf-8")
                os.chmod(secret_file, 0o600)
        self.secret_key: str = env_secret
        self.session_cookie_name: str = os.getenv("SESSION_COOKIE_NAME", "bcs_admin_session")
        self.session_max_age_seconds: int = int(os.getenv("SESSION_MAX_AGE_SECONDS", "43200"))
        self.admin_initial_name: str = os.getenv("ADMIN_INITIAL_NAME", "Owner Admin")
        self.admin_initial_email: str = os.getenv(
            "ADMIN_INITIAL_EMAIL", "admin@baripadacarspa.local"
        )
        self.admin_initial_password: str = os.getenv("ADMIN_INITIAL_PASSWORD", "")
        self.site_base_url: str = os.getenv("SITE_BASE_URL", "http://127.0.0.1:8000").rstrip("/")


@lru_cache
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()
