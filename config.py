"""Application configuration.

Values are read from environment variables (see ``.env.example``). The module
intentionally defaults to a local SQLite database so the project runs with zero
external setup, while remaining fully MySQL-compatible for production.
"""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent

# Load .env sitting next to this file (if present).
load_dotenv(BASE_DIR / ".env")


def _as_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _database_uri() -> str:
    """Return the SQLAlchemy database URI.

    A relative SQLite path (e.g. ``sqlite:///instance/app.sqlite3``) is
    resolved against the project root so the file always lands in a known,
    writable location regardless of Flask's instance-path handling.
    """
    uri = os.getenv("DATABASE_URL")
    if not uri:
        uri = f"sqlite:///{(BASE_DIR / 'instance' / 'minglarent.sqlite3').as_posix()}"

    prefix = "sqlite:///"
    if uri.startswith(prefix) and ":memory:" not in uri:
        raw = uri[len(prefix):]
        if raw and not os.path.isabs(raw):
            raw = (BASE_DIR / raw).resolve()
            uri = prefix + raw.as_posix()
    return uri


class Config:
    """Base configuration shared by all environments."""

    # --- Core ---------------------------------------------------------------
    SECRET_KEY: str = os.getenv("SECRET_KEY", "dev-only-insecure-secret-key")
    FORCE_HTTPS: bool = _as_bool(os.getenv("FORCE_HTTPS"), default=False)

    # --- Session cookie hardening ------------------------------------------
    SESSION_COOKIE_HTTPONLY: bool = True
    SESSION_COOKIE_SAMESITE: str = "Lax"
    SESSION_COOKIE_SECURE: bool = FORCE_HTTPS
    PERMANENT_SESSION_LIFETIME = 60 * 60 * 8  # 8 hours

    # --- Database -----------------------------------------------------------
    # Default to a SQLite file under ``instance/`` for local development.
    SQLALCHEMY_DATABASE_URI: str = _database_uri()
    SQLALCHEMY_TRACK_MODIFICATIONS: bool = False
    SQLALCHEMY_ENGINE_OPTIONS: dict = {"pool_pre_ping": True, "future": True}

    # --- Uploads ------------------------------------------------------------
    _max_mb = int(os.getenv("MAX_CONTENT_LENGTH_MB", "8"))
    MAX_CONTENT_LENGTH: int = _max_mb * 1024 * 1024
    UPLOAD_FOLDER: Path = BASE_DIR / "app" / "static" / "uploads"
    ALLOWED_IMAGE_EXTENSIONS: set[str] = {"png", "jpg", "jpeg", "webp"}

    # --- Third-party integrations ------------------------------------------
    APP_BASE_URL: str = os.getenv("APP_BASE_URL", "http://127.0.0.1:5000")

    GOOGLE_MAPS_API_KEY: str = os.getenv("GOOGLE_MAPS_API_KEY", "")

    PAYMONGO_PUBLIC_KEY: str = os.getenv("PAYMONGO_PUBLIC_KEY", "")
    PAYMONGO_SECRET_KEY: str = os.getenv("PAYMONGO_SECRET_KEY", "")
    PAYMONGO_WEBHOOK_SECRET: str = os.getenv("PAYMONGO_WEBHOOK_SECRET", "")
    PAYMONGO_API_BASE: str = os.getenv("PAYMONGO_API_BASE", "https://api.paymongo.com")

    # --- Domain constants ---------------------------------------------------
    CURRENCY: str = "PHP"
    CURRENCY_SYMBOL: str = "PHP"
    TIMEZONE: str = "Asia/Manila"
    MUNICIPALITY: str = "Minglanilla"
    PROVINCE: str = "Cebu"

    @property
    def is_sqlite(self) -> bool:
        return self.SQLALCHEMY_DATABASE_URI.startswith("sqlite")


class DevelopmentConfig(Config):
    DEBUG = True


class ProductionConfig(Config):
    DEBUG = False
    SESSION_COOKIE_SECURE = True


class TestingConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    WTF_CSRF_ENABLED = False


CONFIG_MAP = {
    "development": DevelopmentConfig,
    "production": ProductionConfig,
    "testing": TestingConfig,
    "default": DevelopmentConfig,
}


def get_config(name: str | None = None):
    """Return a configuration class by name (falls back to development)."""
    return CONFIG_MAP.get((name or "default").lower(), DevelopmentConfig)
