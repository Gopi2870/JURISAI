"""
Central configuration for the AI Legal Aid Multi-Agent System.
Loads credentials from .env or environment variables and provides
environment-specific Config classes.
"""

import os
import secrets
from dotenv import load_dotenv

load_dotenv()

# ── WatsonX ─────────────────────────────────────────────────────────────────
WATSONX_API_KEY    = os.getenv("WATSONX_API_KEY", "")
WATSONX_URL        = os.getenv("WATSONX_URL", "https://eu-de.ml.cloud.ibm.com")
WATSONX_PROJECT_ID = os.getenv("WATSONX_PROJECT_ID", "")
WATSONX_MODEL_ID   = os.getenv("WATSONX_MODEL_ID", "ibm/granite-4-h-small")
AI_PROVIDER        = os.getenv("AI_PROVIDER", "watsonx").strip().lower()
AI_FALLBACK_ON_ERROR = os.getenv("AI_FALLBACK_ON_ERROR", "false").lower() in ("1", "true", "yes")

CHAT_ENDPOINT = f"{WATSONX_URL}/ml/v1/text/chat?version=2023-05-29"

DEFAULT_MAX_TOKENS  = 1024
DEFAULT_TEMPERATURE = 0.3

# ── Application ──────────────────────────────────────────────────────────────
SECRET_KEY       = os.getenv("SECRET_KEY", secrets.token_hex(32))
JWT_EXPIRY_HOURS = int(os.getenv("JWT_EXPIRY_HOURS", "24"))
JWT_REFRESH_EXPIRY_DAYS = int(os.getenv("JWT_REFRESH_EXPIRY_DAYS", "7"))
OTP_EXPIRY_MINS  = int(os.getenv("OTP_EXPIRY_MINS", "10"))
MAX_LOGIN_ATTEMPTS = int(os.getenv("MAX_LOGIN_ATTEMPTS", "5"))
LOCKOUT_MINUTES    = int(os.getenv("LOCKOUT_MINUTES", "15"))
MAX_OTP_ATTEMPTS   = int(os.getenv("MAX_OTP_ATTEMPTS", "5"))

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///legal_aid.db")

UPLOAD_FOLDER      = os.getenv("UPLOAD_FOLDER", "uploads")
MAX_UPLOAD_MB      = int(os.getenv("MAX_UPLOAD_MB", "20"))
ALLOWED_EXTENSIONS = {"pdf", "docx", "doc", "txt", "png", "jpg", "jpeg", "gif", "webp"}

REPORTS_FOLDER = os.getenv("REPORTS_FOLDER", "reports")

# ── Google OAuth (optional) ──────────────────────────────────────────────────
GOOGLE_CLIENT_ID     = os.getenv("GOOGLE_CLIENT_ID", "")
GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET", "")

# ── Legal Domains & Constants ────────────────────────────────────────────────
LEGAL_DOMAINS = [
    "employment", "family", "housing", "criminal",
    "immigration", "consumer", "civil_rights", "business", "other"
]

URGENCY_LEVELS = ["high", "medium", "low"]
CASE_STATUSES = ["active", "pending", "complete", "archived"]
DOC_CATEGORIES = ["contract", "payslip", "notice", "offer_letter", "agreement", "general"]

USER_ROLES = ["citizen", "lawyer", "admin"]
PUBLIC_SIGNUP_ROLES = ["citizen", "lawyer"]

# Security / Debug flags
APP_ENV = os.getenv("APP_ENV", "production").lower()
EXPOSE_DEV_OTP = os.getenv("EXPOSE_DEV_OTP", "false").lower() in ("1", "true", "yes")


class BaseConfig:
    """Base Flask configuration shared across environments."""

    DEBUG = False
    TESTING = False
    SECRET_KEY = SECRET_KEY
    SQLALCHEMY_DATABASE_URI = DATABASE_URL
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    MAX_CONTENT_LENGTH = MAX_UPLOAD_MB * 1024 * 1024
    UPLOAD_FOLDER = UPLOAD_FOLDER
    REPORTS_FOLDER = REPORTS_FOLDER
    EXPOSE_DEV_OTP = EXPOSE_DEV_OTP
    APP_ENV = APP_ENV
    RATE_LIMIT_ENABLED = os.getenv("RATE_LIMIT_ENABLED", "true").lower() in ("1", "true", "yes")
    RATE_LIMIT_API_PER_MIN = int(os.getenv("RATE_LIMIT_API_PER_MIN", "120"))
    RATE_LIMIT_AUTH_PER_MIN = int(os.getenv("RATE_LIMIT_AUTH_PER_MIN", "20"))
    CORS_ORIGINS = [
        o.strip() for o in os.getenv("CORS_ORIGINS", "*").split(",") if o.strip()
    ] or ["*"]
    ENABLE_HSTS = os.getenv("ENABLE_HSTS", "false").lower() in ("1", "true", "yes")


class DevelopmentConfig(BaseConfig):
    """Local development configuration."""

    DEBUG = True
    APP_ENV = "development"
    EXPOSE_DEV_OTP = os.getenv("EXPOSE_DEV_OTP", "true").lower() in ("1", "true", "yes")


class TestingConfig(BaseConfig):
    """Automated testing configuration."""

    TESTING = True
    APP_ENV = "testing"
    SQLALCHEMY_DATABASE_URI = os.getenv("TEST_DATABASE_URL", "sqlite:///:memory:")
    EXPOSE_DEV_OTP = False
    RATE_LIMIT_ENABLED = False


class ProductionConfig(BaseConfig):
    """Production configuration."""

    DEBUG = False
    TESTING = False
    APP_ENV = "production"

    @classmethod
    def validate_security(cls, secret_key: str | None = None) -> None:
        key = secret_key if secret_key is not None else cls.SECRET_KEY
        weak_placeholders = {"changeme", "secret", "dev", "default", "replace-me"}
        if not key or len(key) < 32 or key.strip().lower() in weak_placeholders:
            raise RuntimeError("Production SECRET_KEY must be at least 32 non-default characters.")


CONFIG_MAP = {
    "development": DevelopmentConfig,
    "dev": DevelopmentConfig,
    "testing": TestingConfig,
    "test": TestingConfig,
    "production": ProductionConfig,
    "prod": ProductionConfig,
}


def get_config(env_name: str | None = None) -> type[BaseConfig]:
    """Return the Config class for the given or configured environment."""
    name = (env_name or os.getenv("APP_ENV") or os.getenv("FLASK_ENV") or "production").strip().lower()
    return CONFIG_MAP.get(name, ProductionConfig)


def validate_runtime_config(env_name: str | None = None, config_cls: type[BaseConfig] | None = None) -> list[str]:
    """Validate runtime configuration invariants and return any advisory warnings."""
    cfg = config_cls or get_config(env_name)
    warnings: list[str] = []

    if MAX_UPLOAD_MB <= 0:
        raise RuntimeError("MAX_UPLOAD_MB must be a positive integer.")
    if JWT_EXPIRY_HOURS <= 0:
        raise RuntimeError("JWT_EXPIRY_HOURS must be a positive integer.")
    if cfg.RATE_LIMIT_API_PER_MIN <= 0 or cfg.RATE_LIMIT_AUTH_PER_MIN <= 0:
        raise RuntimeError("Rate limit quotas must be positive integers.")
    if AI_PROVIDER not in ("watsonx", "mock", "fallback"):
        raise RuntimeError(f"Unsupported AI_PROVIDER '{AI_PROVIDER}'.")

    if cfg is ProductionConfig or cfg.APP_ENV == "production":
        ProductionConfig.validate_security(cfg.SECRET_KEY)
        if cfg.EXPOSE_DEV_OTP:
            raise RuntimeError("EXPOSE_DEV_OTP must be false in production environments.")
        if cfg.CORS_ORIGINS == ["*"]:
            warnings.append("CORS_ORIGINS is wildcard '*'; restrict to explicit origins in production.")
        if not WATSONX_API_KEY and AI_PROVIDER == "watsonx":
            warnings.append("WATSONX_API_KEY is unset while AI_PROVIDER='watsonx'.")

    return warnings
