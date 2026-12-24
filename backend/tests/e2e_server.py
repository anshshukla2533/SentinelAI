"""Runs the real API for browser tests, with a local signing key in place of Clerk.

Started by frontend/playwright.config.ts. It hands out sign-in tokens to anyone, so it only
listens on this computer and always uses a new temporary database.
"""

import os
import sys
import tempfile
import time
from pathlib import Path

os.environ.update(
    SENTINEL_ENV="test",
    DATABASE_URL=f"sqlite:///{Path(tempfile.mkdtemp(prefix='sentinel-e2e-'), 'e2e.db').as_posix()}",
    SENTINEL_CLERK_ISSUER="https://e2e.clerk.local",
    SENTINEL_CLERK_JWKS_URL="https://e2e.clerk.local/jwks.json",
    SENTINEL_CLERK_AUDIENCE="",
    SENTINEL_ALLOWED_ORIGINS="http://localhost:3100",
    SENTINEL_BACKGROUND_CHECKS="false",
    SENTINEL_RATE_LIMIT_PER_MINUTE="100000",
    SENTINEL_SMTP_HOST="",
    # Not a secret: a made-up key for these tests only.
    SENTINEL_VAPID_PRIVATE_KEY="AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAMDk",
    SENTINEL_LOG_LEVEL="WARNING",
)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import jwt  # noqa: E402
import uvicorn  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import rsa  # noqa: E402

from app.core import clerk  # noqa: E402
from app.main import app  # noqa: E402
from app.uptime import run_uptime_checks  # noqa: E402

key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
public_key = jwt.algorithms.RSAAlgorithm.to_jwk(key.public_key(), as_dict=True)
public_key.update(kid="e2e", alg="RS256", use="sig")
clerk._fetch_jwks = lambda url: {"keys": [public_key]}


@app.get("/e2e/token/{name}")
def sign_in(name: str):
    now = int(time.time())
    claims = {
        "sub": f"clerk_{name}",
        "email": f"{name}@example.com",
        "email_verified": True,
        "iss": os.environ["SENTINEL_CLERK_ISSUER"],
        "iat": now,
        "exp": now + 3600,
    }
    return {"token": jwt.encode(claims, key, algorithm="RS256", headers={"kid": "e2e"})}


@app.post("/e2e/uptime")
def check_addresses():
    """The background loop is off, so that tests decide when addresses are checked."""
    return {"checked": run_uptime_checks()}


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8100, log_level="warning")
