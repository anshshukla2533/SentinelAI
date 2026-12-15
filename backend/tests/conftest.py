import json
import os
import tempfile
from datetime import datetime, timedelta, timezone
from itertools import count
from pathlib import Path

os.environ["SENTINEL_ENV"] = "test"
os.environ["SENTINEL_CLERK_ISSUER"] = "https://tests.clerk.local"
os.environ["SENTINEL_CLERK_JWKS_URL"] = "https://tests.clerk.local/.well-known/jwks.json"
os.environ["SENTINEL_CLERK_AUDIENCE"] = ""
os.environ["SENTINEL_ALLOWED_ORIGINS"] = "http://localhost:3000"
os.environ["SENTINEL_CLEANUP_ON_STARTUP"] = "false"
os.environ["SENTINEL_LOG_LEVEL"] = "WARNING"
for key in (
    "SENTINEL_SMTP_HOST",
    "SENTINEL_SMTP_USER",
    "SENTINEL_SMTP_PASSWORD",
):
    os.environ.pop(key, None)
os.environ["SENTINEL_SMTP_PORT"] = "587"
os.environ["SENTINEL_SMTP_TIMEOUT"] = "10"
os.environ["SENTINEL_METRICS_RETENTION_DAYS"] = "14"
os.environ["SENTINEL_LOGS_RETENTION_DAYS"] = "30"
os.environ["SENTINEL_REPORTS_RETENTION_DAYS"] = "30"
os.environ["SENTINEL_INCIDENTS_RETENTION_DAYS"] = "180"

test_database_url = os.environ.get("TEST_DATABASE_URL")
if test_database_url:
    os.environ["DATABASE_URL"] = test_database_url
else:
    temp_dir = tempfile.mkdtemp(prefix="sentinel-tests-")
    test_database_url = f"sqlite:///{(Path(temp_dir) / 'test.db').as_posix()}"
    os.environ["DATABASE_URL"] = test_database_url

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from jose import jwk, jwt


def _make_rsa_key():
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    private_pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode("utf-8")
    public_pem = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode("utf-8")
    public_jwk = jwk.construct(public_pem, "RS256").to_dict()
    public_jwk["kid"] = "test-key"
    public_jwk["alg"] = "RS256"
    public_jwk["use"] = "sig"
    return {"private_pem": private_pem, "public_jwk": public_jwk}


@pytest.fixture(scope="session")
def clerk_keys():
    return _make_rsa_key()


@pytest.fixture(scope="session", autouse=True)
def mock_clerk_jwks(clerk_keys):
    from app.core import clerk

    original_fetch = clerk._fetch_jwks
    clerk._fetch_jwks.cache_clear()
    clerk._fetch_jwks = lambda url: {"keys": [clerk_keys["public_jwk"]]}
    yield
    clerk._fetch_jwks = original_fetch
    clerk._fetch_jwks.cache_clear()


@pytest.fixture(scope="session")
def token_factory(clerk_keys):
    def _make(clerk_user_id: str, email: str, exp_delta: timedelta = timedelta(minutes=10)):
        now = datetime.now(timezone.utc)
        claims = {
            "sub": clerk_user_id,
            "email": email,
            "iss": os.environ["SENTINEL_CLERK_ISSUER"],
            "iat": int(now.timestamp()),
            "exp": int((now + exp_delta).timestamp()),
        }
        return jwt.encode(
            claims,
            clerk_keys["private_pem"],
            algorithm="RS256",
            headers={"kid": "test-key"},
        )

    return _make


@pytest.fixture(scope="session")
def forged_token_factory():
    other_keys = _make_rsa_key()

    def _make(clerk_user_id: str, email: str):
        now = datetime.now(timezone.utc)
        claims = {
            "sub": clerk_user_id,
            "email": email,
            "iss": os.environ["SENTINEL_CLERK_ISSUER"],
            "iat": int(now.timestamp()),
            "exp": int((now + timedelta(minutes=10)).timestamp()),
        }
        return jwt.encode(
            claims,
            other_keys["private_pem"],
            algorithm="RS256",
            headers={"kid": "test-key"},
        )

    return _make


@pytest.fixture
def client():
    from app.main import app

    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def db():
    from app.database import SessionLocal

    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


user_counter = count(1)
machine_counter = count(1)


@pytest.fixture
def user_factory(client, token_factory):
    def _create(email: str | None = None, clerk_id: str | None = None):
        index = next(user_counter)
        resolved_email = (email or f"user{index}@test.local").lower()
        resolved_clerk_id = clerk_id or f"clerk_test_{index}"
        token = token_factory(resolved_clerk_id, resolved_email)
        headers = {"Authorization": f"Bearer {token}"}
        response = client.get("/me", headers=headers)
        assert response.status_code == 200, response.text
        return {
            "token": token,
            "headers": headers,
            "profile": response.json(),
            "email": resolved_email,
            "clerk_id": resolved_clerk_id,
        }

    return _create


@pytest.fixture
def machine_factory(client):
    def _create(user, name: str | None = None, hostname: str | None = None, activate: bool = False):
        index = next(machine_counter)
        payload = {
            "name": name or f"machine-{index}",
            "hostname": hostname or f"host-{index}",
        }
        response = client.post("/machines", json=payload, headers=user["headers"])
        assert response.status_code == 200, response.text
        data = response.json()
        result = {
            "machine": data["machine"],
            "key": data["machine_api_key"],
            "headers": {"X-Machine-Key": data["machine_api_key"]},
            "json": payload,
        }
        if activate:
            verify = client.get("/agent/verify", headers=result["headers"])
            assert verify.status_code == 200, verify.text
        return result

    return _create
