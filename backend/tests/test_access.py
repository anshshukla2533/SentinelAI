"""API tokens, push alerts, tags, dependencies, and adaptive limits."""

import json
import threading
from datetime import timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app import baseline, webpush
from app.core import config
from app.core.time import utcnow
from app.database import SessionLocal
from app.models import ApiToken, Metric, PushSubscription, Service
from app.notifications import deliver_pending


@pytest.fixture
def team(client, user_factory, machine_factory):
    owner = user_factory()
    return {"owner": owner["headers"], "agent": machine_factory(owner, activate=True)["headers"], "person": owner}


def join(client, owner, person, role):
    workspace_id = client.get("/organizations/current", headers=owner).json()["id"]
    invitation = {"email": person["email"], "role": role}
    token = client.post("/organizations/current/invitations", json=invitation, headers=owner).json()["token"]
    client.post("/invitations/accept", json={"token": token}, headers=person["headers"])
    return {**person["headers"], "X-Workspace-Id": workspace_id}


def report(client, team, name, running=True):
    body = {"service_name": name, "running": running}
    return client.post("/services/health", json=body, headers=team["agent"]).json()


# --- API tokens ---


def test_tokens_read_one_workspace_and_nothing_else(client, team, user_factory):
    service_id = report(client, team, "web", running=False)["service_id"]
    created = client.post("/api-tokens", json={"name": " Grafana "}, headers=team["owner"])
    assert created.status_code == 201, created.text
    secret = created.json()["token"]
    token = {"Authorization": f"Bearer {secret}"}

    incident_id = client.get("/incidents", headers=token).json()[0]["id"]
    for path in (
        "/machines", "/services", "/logs", "/reports", "/metrics", "/metrics/history?range=1h",
        f"/services/{service_id}", f"/services/{service_id}/dependencies",
        f"/incidents/{incident_id}/context", f"/incidents/{incident_id}/export",
    ):
        assert client.get(path, headers=token).status_code == 200, path
    # Everything else is closed, also routes that every member can read.
    for path in ("/me", "/organizations", "/organizations/current/members", "/notification-channels", "/api-tokens", "/push"):
        assert client.get(path, headers=token).status_code == 403, path
    assert client.post(f"/incidents/{incident_id}/notes", json={"message": "x"}, headers=token).status_code == 403
    assert client.patch(f"/incidents/{incident_id}/status", json={"status": "resolved"}, headers=token).status_code == 403
    assert client.put(f"/services/{service_id}/tags", json={"tags": []}, headers=token).status_code == 403
    assert client.post("/api-tokens", json={"name": "x"}, headers=token).status_code == 403
    # Agents and scripts do not share credentials.
    assert client.post("/logs", json={"service_name": "x", "level": "info", "message": "x"}, headers=token).status_code == 401

    listed = client.get("/api-tokens", headers=team["owner"]).json()[0]
    assert listed["name"] == "Grafana" and listed["last_used_at"] and secret not in json.dumps(listed)
    with SessionLocal() as db:
        assert secret not in db.get(ApiToken, listed["id"]).token_hash

    stranger = user_factory()
    other = client.get("/organizations/current", headers=stranger["headers"]).json()["id"]
    assert client.get("/machines", headers={**token, "X-Workspace-Id": other}).status_code == 403
    assert client.delete(f"/api-tokens/{listed['id']}", headers=stranger["headers"]).status_code == 404
    assert client.delete(f"/api-tokens/{listed['id']}", headers=team["owner"]).status_code == 204
    assert client.get("/machines", headers=token).status_code == 401


def test_every_token_route_exists():
    from app.auth import API_TOKEN_ROUTES
    from app.main import app

    readable = {path for path, item in app.openapi()["paths"].items() if "get" in item}
    assert API_TOKEN_ROUTES - readable == set()


def test_tokens_end_with_time_and_with_membership(client, team, user_factory):
    admin = user_factory()
    headers = join(client, team["owner"], admin, "admin")
    member = join(client, team["owner"], user_factory(), "member")
    assert client.post("/api-tokens", json={"name": "x"}, headers=member).status_code == 403
    created = client.post("/api-tokens", json={"name": "a", "days": 1}, headers=headers).json()
    token = {"Authorization": f"Bearer {created['token']}"}
    assert client.get("/machines", headers=token).status_code == 200
    with SessionLocal() as db:
        db.get(ApiToken, created["id"]).expires_at = utcnow() - timedelta(seconds=1)
        db.commit()
    assert client.get("/machines", headers=token).status_code == 401

    forever = client.post("/api-tokens", json={"name": "b", "days": None}, headers=headers).json()
    assert forever["expires_at"] is None
    people = client.get("/organizations/current/members", headers=team["owner"]).json()
    admin_id = next(item["user_id"] for item in people if item["email"] == admin["email"])
    assert client.delete(f"/organizations/current/members/{admin_id}", headers=team["owner"]).status_code == 204
    assert client.get("/machines", headers={"Authorization": f"Bearer {forever['token']}"}).status_code == 401
    assert client.get("/api-tokens", headers=team["owner"]).json() == []


# --- Push alerts ---


def test_encryption_matches_the_published_example():
    """RFC 8291, section 5."""
    body = webpush.encrypt(
        b"When I grow up, I want to be a watermelon",
        "BCVxsr7N_eNgVRqvHtD0zTZsEc6-VV-JvLexhqUzORcxaOzi6-AYWXvTBHm4bjyPjs7Vd8pZGH6SRpkNtoIAiw4",
        "BTBZMqHH6r4Tts7J_aSIgg",
        sender=webpush.private_key("yfWPiYE-n46HLnH0KqZOF1fJJU3MYrct3AELtAQ-oRw"),
        salt=webpush.b64decode("DGv6ra1nlYgDCS1FRnbzlw"),
    )
    assert webpush.b64encode(body) == (
        "DGv6ra1nlYgDCS1FRnbzlwAAEABBBP4z9KsN6nGRTbVYI_c7VJSPQTBtkgcy27mlmlMoZIIgDll6e3vCYLocInmYWAmS6Tlz"
        "AC8wEqKK6PBru3jl7A_yl95bQpu6cVPTpK4Mqgkf1CXztLVBSt2Ks3oZwbuwXPXLWyouBWLVWGNWQexSgSxsj_Qulcy4a-fN"
    )


@pytest.fixture
def browser(monkeypatch):
    """A push service with one browser behind it that can read its messages."""
    key = ec.generate_private_key(ec.SECP256R1())
    auth = b"0123456789abcdef"

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = self.rfile.read(int(self.headers["Content-Length"]))
            server.seen.append((self.headers, body))
            self.send_response(server.status)
            self.end_headers()

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    server.seen, server.status = [], 201
    threading.Thread(target=server.serve_forever, daemon=True).start()

    def read(body):
        salt, sender = body[:16], body[21:86]
        shared = key.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), sender))
        secret = webpush._hkdf(auth, shared, b"WebPush: info\x00" + webpush.public_bytes(key) + sender, 32)
        content_key = webpush._hkdf(salt, secret, b"Content-Encoding: aes128gcm\x00", 16)
        nonce = webpush._hkdf(salt, secret, b"Content-Encoding: nonce\x00", 12)
        return json.loads(AESGCM(content_key).decrypt(nonce, body[86:], None).rstrip(b"\x02"))

    server.read = read
    server.subscription = {
        "endpoint": f"http://127.0.0.1:{server.server_port}/send/abc",
        "keys": {"p256dh": webpush.b64encode(webpush.public_bytes(key)), "auth": webpush.b64encode(auth)},
        "label": "Chrome on Android",
    }
    vapid = webpush.b64encode((12345).to_bytes(32, "big"))
    monkeypatch.setattr(config, "VAPID_PRIVATE_KEY", vapid)
    monkeypatch.setattr(config, "VAPID_PUBLIC_KEY", config.vapid_public_key(vapid))
    monkeypatch.setattr(config, "VAPID_CONTACT", "https://sentinel.example.com")
    yield server
    server.shutdown()
    server.server_close()


def test_critical_incidents_reach_the_device(client, team, browser):
    device = client.post("/push/devices", json=browser.subscription, headers=team["owner"])
    assert device.status_code == 201, device.text
    # Adding the same browser again changes it instead of sending everything twice.
    client.post("/push/devices", json=browser.subscription, headers=team["owner"])
    settings = client.get("/push", headers=team["owner"]).json()
    assert len(settings["devices"]) == 1

    busy = {"service_name": "web", "running": True, "process_cpu": 95}
    client.post("/services/health", json=busy, headers=team["agent"])
    deliver_pending()
    assert browser.seen == []  # Only a warning.
    incident_id = report(client, team, "web", running=False)["incident_id"]
    deliver_pending()
    assert len(browser.seen) == 1
    headers, body = browser.seen[0]
    message = browser.read(body)
    assert "web" in message["title"]
    assert message["url"].startswith(f"/dashboard/alerts?id={incident_id}&workspace=")
    assert b"web" not in body

    signed, _, public = headers["Authorization"].removeprefix("vapid t=").partition(", k=")
    assert public == settings["public_key"]
    point = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), webpush.b64decode(public))
    audience = f"http://127.0.0.1:{browser.server_port}"
    assert jwt.decode(signed, point, algorithms=["ES256"], audience=audience)["sub"] == "https://sentinel.example.com"
    assert headers["Content-Encoding"] == "aes128gcm" and headers["TTL"] == "3600"


def test_devices_belong_to_one_person(client, team, browser, user_factory):
    device_id = client.post("/push/devices", json=browser.subscription, headers=team["owner"]).json()["id"]
    other = user_factory()
    member = join(client, team["owner"], other, "viewer")
    assert client.get("/push", headers=member).json()["devices"] == []
    assert client.delete(f"/push/devices/{device_id}", headers=member).status_code == 404
    assert client.post(f"/push/devices/{device_id}/test", headers=member).status_code == 404
    # The next person to use this browser takes it over.
    assert client.post("/push/devices", json=browser.subscription, headers=member).status_code == 201
    assert client.get("/push", headers=team["owner"]).json()["devices"] == []
    # Leaving the workspace ends the alerts.
    user_id = client.get("/me", headers=member).json()["id"]
    assert client.delete(f"/organizations/current/members/{user_id}", headers=member).status_code == 204
    with SessionLocal() as db:
        assert db.query(PushSubscription).filter(PushSubscription.user_id == user_id).count() == 0


def test_blocked_devices_are_removed(client, team, browser):
    device_id = client.post("/push/devices", json=browser.subscription, headers=team["owner"]).json()["id"]
    path = f"/push/devices/{device_id}/test"
    assert client.post(path, headers=team["owner"]).json() == {"state": "sent", "error": None}
    browser.status = 500
    assert client.post(path, headers=team["owner"]).json()["error"] == "Push service returned HTTP 500"
    browser.status = 410
    assert "no longer accepts" in client.post(path, headers=team["owner"]).json()["error"]
    assert client.get("/push", headers=team["owner"]).json()["devices"] == []


def test_unusable_subscriptions_are_refused(client, team, browser, monkeypatch):
    good = browser.subscription
    for bad in (
        {**good, "endpoint": "file:///etc/passwd"},
        {**good, "keys": {**good["keys"], "auth": "short"}},
        {**good, "keys": {**good["keys"], "p256dh": webpush.b64encode(b"\x04" + b"\x01" * 64)}},
        {**good, "keys": {**good["keys"], "p256dh": "ü"}},
    ):
        assert client.post("/push/devices", json=bad, headers=team["owner"]).status_code == 422
    monkeypatch.setattr(config, "VAPID_PRIVATE_KEY", "")
    assert client.post("/push/devices", json=good, headers=team["owner"]).status_code == 409
    with pytest.raises(RuntimeError):
        config.vapid_public_key("nonsense")


# --- Tags and dependencies ---


def test_tags(client, team, user_factory):
    service_id = report(client, team, "web")["service_id"]
    path = f"/services/{service_id}/tags"
    seen = client.get(f"/services/{service_id}", headers=team["owner"]).json()["last_seen_at"]
    saved = client.put(path, json={"tags": ["Production", " production ", "team  a", ""]}, headers=team["owner"])
    assert saved.json() == {"tags": ["production", "team a"]}
    service = client.get("/services", headers=team["owner"]).json()[0]
    assert service["tags"] == ["production", "team a"] and service["last_seen_at"] == seen
    assert client.put(path, json={"tags": ["x" * 31]}, headers=team["owner"]).status_code == 422
    assert client.put(path, json={"tags": ["x"]}, headers=join(client, team["owner"], user_factory(), "viewer")).status_code == 403
    assert client.put(path, json={"tags": ["x"]}, headers=user_factory()["headers"]).status_code == 404


def test_incidents_show_what_they_affect_and_what_may_cause_them(client, team, user_factory, machine_factory):
    web, api, db = (report(client, team, name)["service_id"] for name in ("web", "api", "db"))

    def need(service, *others, headers=team["owner"]):
        return client.put(f"/services/{service}/dependencies", json={"service_ids": list(others)}, headers=headers)

    assert need(web, api).status_code == 200
    assert need(api, db).status_code == 200
    # A loop must not hang.
    linked = need(db, web).json()
    assert [(item["name"], item["direct"]) for item in linked["needed_by"]] == [("api", True), ("web", False)]
    assert need(db).json()["needs"] == []
    assert need(web, web).status_code == 409
    stranger = user_factory()
    foreign = client.post(
        "/services/health", json={"service_name": "x", "running": True}, headers=machine_factory(stranger, activate=True)["headers"]
    ).json()["service_id"]
    assert need(web, foreign).status_code == 404
    assert need(web, api, headers=stranger["headers"]).status_code == 404

    db_incident = report(client, team, "db", running=False)["incident_id"]
    web_incident = report(client, team, "web", running=False)["incident_id"]
    cause = client.get(f"/incidents/{web_incident}/context", headers=team["owner"]).json()
    assert [(item["name"], item["incident_id"]) for item in cause["possible_causes"]] == [("db", db_incident)]
    assert cause["affects"] == []
    effect = client.get(f"/incidents/{db_incident}/context", headers=team["owner"]).json()
    assert [item["name"] for item in effect["affects"]] == ["api", "web"]


# --- Adaptive limits ---


def fill_history(service_id, days, cpu):
    with SessionLocal() as db:
        service = db.get(Service, service_id)
        for day in range(1, days + 1):
            for minute in range(6):
                db.add(
                    Metric(
                        user_id=service.user_id, organization_id=service.organization_id, machine_id=service.machine_id,
                        service_name=service.name, cpu=cpu(day), memory=30,
                        created_at=utcnow() - timedelta(days=day, minutes=minute),
                    )
                )
        db.commit()


def test_usual_ignores_one_bad_day():
    assert baseline.usual([20, 21, 19, 20, 22, 18, 95]) == baseline.Usual(20, 35)
    assert baseline.usual([10, 30, 50, 70, 20, 60, 40]).limit > 90


def test_adaptive_limits_warn_about_unusual_load(client, team, user_factory):
    def measure(cpu):
        metric = {"service_name": "batch", "cpu": cpu, "memory": 30}
        assert client.post("/metrics", json=metric, headers=team["agent"]).status_code == 200
        return client.post("/analysis/run", json={"service_name": "batch"}, headers=team["agent"]).json()

    def detail():
        return client.get(f"/services/{service_id}", headers=team["owner"]).json()["adaptive"]

    measure(20)
    service_id = client.get("/services", headers=team["owner"]).json()[0]["id"]
    path = f"/services/{service_id}/adaptive"
    assert client.put(path, json={"enabled": True}, headers=join(client, team["owner"], user_factory(), "member")).status_code == 403
    assert client.put(path, json={"enabled": True}, headers=team["owner"]).json() == {"enabled": True}

    fill_history(service_id, 6, lambda day: 20)
    baseline._cache.clear()
    assert detail() == {"enabled": True, "days": 6, "needed_days": 7, "cpu": None, "memory": None}
    assert "unusual" not in measure(20)["summary"]

    with SessionLocal() as db:
        db.query(Metric).filter(Metric.created_at < utcnow() - timedelta(hours=12)).delete()
        db.commit()
    fill_history(service_id, 10, lambda day: 18 + day % 4)
    baseline._cache.clear()
    assert detail()["days"] == 10 and 30 < detail()["cpu"]["limit"] < 40
    assert "unusual" not in measure(22)["summary"]
    # 70% is far below the fixed limit of 90%, but this service never does that at this hour.
    for _ in range(12):
        result = measure(70)
    assert result["risk_level"] in {"warning", "critical"}
    assert "CPU is unusual at" in result["summary"] and "usually" in result["summary"]
    assert "Memory is unusual" not in result["summary"]
    client.put(path, json={"enabled": False}, headers=team["owner"])
    assert "unusual" not in measure(70)["summary"]
