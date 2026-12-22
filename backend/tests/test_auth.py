import time
from datetime import timedelta

import jwt
import pytest


def test_protected_endpoints_reject_missing_and_legacy_tokens(client):
    assert client.get("/me").status_code == 401
    assert client.get("/me", headers={"Authorization": "Bearer sk_machine_fake"}).status_code == 401
    assert (
        client.get(
            "/me?registration_token=old-token",
            headers={"X-Registration-Token": "old-token"},
        ).status_code
        == 401
    )
    assert client.post("/auth/login", json={"email": "a@b.test", "password": "x"}).status_code in (404, 405)
    assert client.post("/auth/signup", json={"email": "a@b.test", "password": "x"}).status_code in (404, 405)


def test_forged_clerk_token_rejected(client, forged_token_factory):
    token = forged_token_factory("clerk_forged", "forged@test.local")
    response = client.get("/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid Clerk session"


def test_expired_clerk_token_rejected(client, token_factory):
    token = token_factory("clerk_expired", "expired@test.local", exp_delta=timedelta(minutes=-5))
    response = client.get("/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 401


@pytest.mark.parametrize("problem", ["wrong issuer", "no expiry", "no subject", "unsigned"])
def test_invalid_clerk_claims_rejected(client, clerk_keys, problem):
    claims = {"sub": "clerk_bad", "iss": "https://tests.clerk.local", "exp": int(time.time()) + 600}
    key, algorithm = clerk_keys["private_pem"], "RS256"
    if problem == "wrong issuer":
        claims["iss"] = "https://other.clerk.local"
    elif problem == "no expiry":
        del claims["exp"]
    elif problem == "no subject":
        del claims["sub"]
    else:
        key, algorithm = None, "none"
    token = jwt.encode(claims, key, algorithm=algorithm, headers={"kid": "test-key"})
    assert client.get("/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_missing_clerk_config_returns_503(client, token_factory, monkeypatch):
    from app.core import clerk

    token = token_factory("clerk_no_config", "no-config@test.local")
    monkeypatch.setattr(clerk, "CLERK_ISSUER", None)
    monkeypatch.setattr(clerk, "CLERK_JWKS_URL", None)
    response = client.get("/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 503
    assert "not configured" in response.json()["detail"]


def test_valid_clerk_token_and_machine_key_lifecycle(client, user_factory, machine_factory):
    user = user_factory()
    profile = user["profile"]
    assert profile["email"] == user["email"]
    assert profile["clerk_user_id"] == user["clerk_id"]

    organization = client.get("/organizations/current", headers=user["headers"])
    assert organization.status_code == 200
    assert organization.json()["id"] == f"user_{profile['id']}"

    machine = machine_factory(user)
    assert machine["machine"]["status"] == "pending"

    verify = client.get("/agent/verify", headers=machine["headers"])
    assert verify.status_code == 200
    assert verify.json()["name"] == machine["machine"]["name"]

    machines = client.get("/machines", headers=user["headers"])
    assert machines.status_code == 200
    assert machines.json()[0]["status"] == "active"

    metric = client.post(
        "/metrics",
        headers={"Authorization": f"Bearer {machine['key']}"},
        json={"service_name": "api", "cpu": 10, "memory": 20},
    )
    assert metric.status_code == 200

    revoked = client.delete(f"/machines/{machine['machine']['id']}", headers=user["headers"])
    assert revoked.status_code == 200
    assert client.get("/agent/verify", headers=machine["headers"]).status_code == 401
    assert (
        client.post(
            "/metrics",
            headers=machine["headers"],
            json={"service_name": "api", "cpu": 10, "memory": 20},
        ).status_code
        == 401
    )
