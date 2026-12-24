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


# A request can hold one database connection while it waits for a worker thread. If more requests
# run than there are connections, every thread can end up waiting for one and the server stalls.
# Extra requests therefore wait before they start. The pool is twice as large, because work that
# continues after the response needs a second connection.
MAX_ACTIVE_REQUESTS = 15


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
NOTIFICATIONS_RETENTION_DAYS = _env_int("SENTINEL_NOTIFICATIONS_RETENTION_DAYS", 30)
AUDIT_RETENTION_DAYS = _env_int("SENTINEL_AUDIT_RETENTION_DAYS", 365)
UPTIME_RETENTION_DAYS = _env_int("SENTINEL_UPTIME_RETENTION_DAYS", 30)


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name, "").strip().lower()
    return raw in {"1", "true", "yes"} if raw else default


# Turn off when a deployment runs `python -m app.migrations` as its own step.
MIGRATE_ON_STARTUP = _env_bool("SENTINEL_MIGRATE_ON_STARTUP", True)
# Public path prefix when a proxy strips it before forwarding, for example /api.
ROOT_PATH = os.getenv("SENTINEL_ROOT_PATH", "").rstrip("/")
CLEANUP_ON_STARTUP = _env_bool("SENTINEL_CLEANUP_ON_STARTUP", False)

# Offline checks and notification retries.
BACKGROUND_CHECKS = _env_bool("SENTINEL_BACKGROUND_CHECKS", True)
BACKGROUND_INTERVAL_SECONDS = max(5, _env_int("SENTINEL_BACKGROUND_INTERVAL", 15))
OFFLINE_AFTER_SECONDS = max(30, _env_int("SENTINEL_OFFLINE_AFTER", 90))
NOTIFICATIONS_ENABLED = _env_bool("SENTINEL_NOTIFICATIONS_ENABLED", True)
# Webhooks to loopback/private addresses are useful locally but unsafe on a shared server.
ALLOW_PRIVATE_WEBHOOKS = _env_bool("SENTINEL_ALLOW_PRIVATE_WEBHOOKS", not IS_PRODUCTION)
# The same for uptime checks. Allow it when this server should watch machines on your own network.
ALLOW_PRIVATE_CHECKS = _env_bool("SENTINEL_ALLOW_PRIVATE_CHECKS", not IS_PRODUCTION)

# Alerts on phones and desktops are on once this key is set. Create one with `python -m app.webpush`.
VAPID_PRIVATE_KEY = os.getenv("SENTINEL_VAPID_PRIVATE_KEY", "").strip()


def vapid_public_key(private: str) -> str | None:
    if not private:
        return None
    from app.webpush import b64encode, private_key, public_bytes

    try:
        return b64encode(public_bytes(private_key(private)))
    except ValueError as error:
        raise RuntimeError("SENTINEL_VAPID_PRIVATE_KEY is not valid. Create one with python -m app.webpush") from error


VAPID_PUBLIC_KEY = vapid_public_key(VAPID_PRIVATE_KEY)

REPORT_COOLDOWN_MINUTES = _env_int("SENTINEL_REPORT_COOLDOWN_MINUTES", 15)

# Request limits. The rate limit is per credential and per worker process; 0 disables it.
RATE_LIMIT_PER_MINUTE = _env_int("SENTINEL_RATE_LIMIT_PER_MINUTE", 1200)
MAX_BODY_BYTES = _env_int("SENTINEL_MAX_BODY_BYTES", 65536)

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
# Push services want an address of whoever runs this server, in case messages cause trouble.
VAPID_CONTACT = os.getenv("SENTINEL_VAPID_CONTACT", "").strip() or ALLOWED_ORIGINS[0]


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

    if VAPID_PRIVATE_KEY and not VAPID_CONTACT.startswith(("https://", "mailto:")):
        errors.append("SENTINEL_VAPID_CONTACT must start with https:// or mailto:")

    if errors:
        raise RuntimeError("Invalid production configuration: " + "; ".join(errors))
