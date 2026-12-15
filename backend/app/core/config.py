import os
from pathlib import Path

from dotenv import load_dotenv

APP_DIR = Path(__file__).resolve().parents[1]
BACKEND_ROOT = Path(__file__).resolve().parents[2]
PROJECT_ROOT = Path(__file__).resolve().parents[3]

load_dotenv(BACKEND_ROOT / ".env")

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./sentinel.db")
APP_ENV = os.getenv("SENTINEL_ENV", "development").strip().lower()
IS_PRODUCTION = APP_ENV == "production"

CLERK_ISSUER = os.getenv("SENTINEL_CLERK_ISSUER")
CLERK_JWKS_URL = os.getenv("SENTINEL_CLERK_JWKS_URL")
CLERK_AUDIENCE = os.getenv("SENTINEL_CLERK_AUDIENCE")

SMTP_HOST = os.getenv("SENTINEL_SMTP_HOST")
SMTP_PORT = int(os.getenv("SENTINEL_SMTP_PORT", "587"))
SMTP_USER = os.getenv("SENTINEL_SMTP_USER")
SMTP_PASSWORD = os.getenv("SENTINEL_SMTP_PASSWORD")
SMTP_FROM = os.getenv("SENTINEL_SMTP_FROM", SMTP_USER or "alerts@sentinel-ai.local")
SMTP_USE_TLS = os.getenv("SENTINEL_SMTP_TLS", "true").lower() != "false"


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    try:
        return int(raw)
    except ValueError as error:
        raise RuntimeError(f"{name} must be an integer") from error


SMTP_TIMEOUT = _env_int("SENTINEL_SMTP_TIMEOUT", 10)

METRICS_RETENTION_DAYS = _env_int("SENTINEL_METRICS_RETENTION_DAYS", 14)
LOGS_RETENTION_DAYS = _env_int("SENTINEL_LOGS_RETENTION_DAYS", 30)
REPORTS_RETENTION_DAYS = _env_int("SENTINEL_REPORTS_RETENTION_DAYS", 30)
INCIDENTS_RETENTION_DAYS = _env_int("SENTINEL_INCIDENTS_RETENTION_DAYS", 180)
CLEANUP_ON_STARTUP = os.getenv("SENTINEL_CLEANUP_ON_STARTUP", "false").strip().lower() in {"1", "true", "yes"}

LOG_LEVEL = os.getenv("SENTINEL_LOG_LEVEL", "INFO").strip().upper() or "INFO"


def get_smtp_settings() -> dict | None:
    if not SMTP_HOST:
        return None
    return {
        "host": SMTP_HOST,
        "port": SMTP_PORT,
        "user": SMTP_USER,
        "password": SMTP_PASSWORD,
        "from": SMTP_FROM,
        "use_tls": SMTP_USE_TLS,
        "timeout": SMTP_TIMEOUT,
    }


def _parse_allowed_origins():
    raw = os.getenv("SENTINEL_ALLOWED_ORIGINS", "")
    origins = [o.strip().rstrip("/") for o in raw.split(",") if o.strip()]
    if origins:
        return origins
    return [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ]


ALLOWED_ORIGINS = _parse_allowed_origins()


def validate_config() -> None:
    if not IS_PRODUCTION:
        return

    errors = []
    if not os.getenv("SENTINEL_ALLOWED_ORIGINS", "").strip():
        errors.append("SENTINEL_ALLOWED_ORIGINS must be set in production")
    if not (CLERK_ISSUER or CLERK_JWKS_URL):
        errors.append("SENTINEL_CLERK_ISSUER or SENTINEL_CLERK_JWKS_URL must be set in production")
    if CLERK_JWKS_URL and not CLERK_JWKS_URL.startswith("https://"):
        errors.append("SENTINEL_CLERK_JWKS_URL must use https in production")
    if SMTP_HOST and not (1 <= SMTP_PORT <= 65535):
        errors.append("SENTINEL_SMTP_PORT must be between 1 and 65535")
    if SMTP_TIMEOUT <= 0:
        errors.append("SENTINEL_SMTP_TIMEOUT must be greater than 0")

    if errors:
        raise RuntimeError("Invalid production configuration: " + "; ".join(errors))
