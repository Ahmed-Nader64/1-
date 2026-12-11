"""Application configuration classes for FORGE."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

_DEFAULT_DEV_SECRET = "dev-insecure-change-me"


def normalize_database_url(url: str | None) -> str | None:
    """Normalize PostgreSQL connection URLs to use the psycopg (v3) driver."""
    if not url:
        return None
    if url.startswith("postgres://"):
        return url.replace("postgres://", "postgresql+psycopg://", 1)
    if url.startswith("postgresql://"):
        return url.replace("postgresql://", "postgresql+psycopg://", 1)
    return url


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


class BaseConfig:
    """Shared defaults across all environments."""

    SQLALCHEMY_TRACK_MODIFICATIONS: bool = False
    SQLALCHEMY_ENGINE_OPTIONS: dict = {"pool_pre_ping": True, "pool_recycle": 300}
    MAX_CONTENT_LENGTH: int = 1 * 1024 * 1024

    # Cookie & CSRF security defaults
    SESSION_COOKIE_HTTPONLY: bool = True
    SESSION_COOKIE_SAMESITE: str = "Lax"
    REMEMBER_COOKIE_HTTPONLY: bool = True
    REMEMBER_COOKIE_SAMESITE: str = "Lax"
    WTF_CSRF_ENABLED: bool = True

    AUTH_RATE_LIMIT_ENABLED: bool = True
    AUTH_RATE_LIMIT_MAX_ATTEMPTS: int = 10
    AUTH_RATE_LIMIT_WINDOW_SECONDS: int = 300
    LOG_TO_FILE: bool = True
    TRUST_PROXY_HEADERS: bool = False

    def __init__(self) -> None:
        self.SECRET_KEY: str = os.environ.get("SECRET_KEY") or _DEFAULT_DEV_SECRET
        self.LOG_LEVEL: str = os.environ.get("LOG_LEVEL", "INFO").upper()
        self.LOG_DIR: str = os.environ.get("LOG_DIR", str(BASE_DIR / "logs"))
        self.LOG_TO_FILE: bool = _env_bool("LOG_TO_FILE", self.LOG_TO_FILE)
        self.TRUST_PROXY_HEADERS: bool = _env_bool("TRUST_PROXY_HEADERS", self.TRUST_PROXY_HEADERS)
        self.AUTH_RATE_LIMIT_ENABLED: bool = _env_bool(
            "AUTH_RATE_LIMIT_ENABLED", self.AUTH_RATE_LIMIT_ENABLED
        )
        self.AUTH_RATE_LIMIT_MAX_ATTEMPTS: int = int(
            os.environ.get("AUTH_RATE_LIMIT_MAX_ATTEMPTS", self.AUTH_RATE_LIMIT_MAX_ATTEMPTS)
        )
        self.AUTH_RATE_LIMIT_WINDOW_SECONDS: int = int(
            os.environ.get(
                "AUTH_RATE_LIMIT_WINDOW_SECONDS", self.AUTH_RATE_LIMIT_WINDOW_SECONDS
            )
        )
        # Optional external LLM endpoint for Weekly Review & Coach synthesis (falls back to grounded local synthesis)
        self.FORGE_AI_API_URL: str | None = os.environ.get("FORGE_AI_API_URL") or None
        self.FORGE_AI_API_KEY: str | None = os.environ.get("FORGE_AI_API_KEY") or None
        self.FORGE_AI_MODEL: str = os.environ.get("FORGE_AI_MODEL", "gpt-4o-mini")

    def validate(self) -> None:
        """Hook for environment-specific startup validation."""
        return None


class DevelopmentConfig(BaseConfig):
    """Local development configuration targeting PostgreSQL."""

    DEBUG: bool = True

    def __init__(self) -> None:
        super().__init__()
        self.SQLALCHEMY_DATABASE_URI: str = (
            normalize_database_url(os.environ.get("DATABASE_URL"))
            or "postgresql+psycopg://forge_user:forge_pass@localhost:5432/forge_dev"
        )


class TestingConfig(BaseConfig):
    """Automated test configuration.

    Uses TEST_DATABASE_URL (PostgreSQL) when provided; falls back to an
    in-memory SQLite database when no local PostgreSQL test instance is set.
    """

    TESTING: bool = True
    AUTH_RATE_LIMIT_ENABLED: bool = False
    LOG_TO_FILE: bool = False

    def __init__(self) -> None:
        super().__init__()
        test_db = normalize_database_url(os.environ.get("TEST_DATABASE_URL"))
        self.SQLALCHEMY_DATABASE_URI: str = test_db or "sqlite:///:memory:"
        self.SQLALCHEMY_ENGINE_OPTIONS = (
            {"pool_pre_ping": True, "pool_recycle": 300}
            if test_db and not test_db.startswith("sqlite")
            else {}
        )
        self.LOG_LEVEL = "WARNING"


class ProductionConfig(BaseConfig):
    """Hardened production configuration."""

    DEBUG: bool = False
    SESSION_COOKIE_SECURE: bool = True
    REMEMBER_COOKIE_SECURE: bool = True
    PREFERRED_URL_SCHEME: str = "https"
    LOG_TO_FILE: bool = False
    TRUST_PROXY_HEADERS: bool = True

    def __init__(self) -> None:
        super().__init__()
        self.SQLALCHEMY_DATABASE_URI: str | None = normalize_database_url(
            os.environ.get("DATABASE_URL")
        )

    def validate(self) -> None:
        env_secret = os.environ.get("SECRET_KEY")
        if not env_secret or env_secret == _DEFAULT_DEV_SECRET:
            raise RuntimeError(
                "ProductionConfig requires a strong SECRET_KEY environment variable."
            )
        if not self.SQLALCHEMY_DATABASE_URI:
            raise RuntimeError(
                "ProductionConfig requires DATABASE_URL environment variable."
            )


CONFIG_MAP: dict[str, type[BaseConfig]] = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "production": ProductionConfig,
}
