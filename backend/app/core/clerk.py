import json
import logging
import urllib.request
from functools import lru_cache

import jwt
from fastapi import HTTPException, status

from app.core.config import CLERK_AUDIENCE, CLERK_ISSUER, CLERK_JWKS_URL


def _jwks_url() -> str | None:
    if CLERK_JWKS_URL:
        return CLERK_JWKS_URL
    if CLERK_ISSUER:
        return CLERK_ISSUER.strip().rstrip("/") + "/.well-known/jwks.json"
    return None


@lru_cache(maxsize=8)
def _fetch_jwks(url: str) -> dict:
    try:
        with urllib.request.urlopen(url, timeout=10) as response:
            payload = response.read().decode("utf-8")
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Unable to fetch Clerk signing keys",
        )
    return json.loads(payload)


def _find_key(jwks_payload: dict, kid: str | None) -> dict | None:
    return next(
        (key for key in jwks_payload.get("keys", []) if key.get("kid") == kid),
        None,
    )


def verify_clerk_token(token: str) -> dict:
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")

    jwks_url = _jwks_url()
    if not jwks_url:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Clerk verification is not configured",
        )

    try:
        headers = jwt.get_unverified_header(token)
        kid = headers.get("kid")
        jwks_payload = _fetch_jwks(jwks_url)
        matching_key = _find_key(jwks_payload, kid)

        if matching_key is None:
            _fetch_jwks.cache_clear()
            jwks_payload = _fetch_jwks(jwks_url)
            matching_key = _find_key(jwks_payload, kid)

        if matching_key is None:
            logging.getLogger("sentinel").warning("Clerk token rejected: key %s is not at %s", kid, jwks_url)
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid Clerk session")

        return jwt.decode(
            token,
            jwt.PyJWK(matching_key, algorithm="RS256").key,
            algorithms=["RS256"],
            issuer=CLERK_ISSUER.strip().rstrip("/") if CLERK_ISSUER else None,
            audience=CLERK_AUDIENCE,
            options={"verify_aud": bool(CLERK_AUDIENCE), "require": ["exp", "sub"]},
            # Tolerate small clock differences between Clerk and this server.
            leeway=10,
        )
    except HTTPException:
        raise
    except Exception as error:
        logging.getLogger("sentinel").warning("Clerk token rejected: %s: %s", type(error).__name__, error)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid Clerk session")