from datetime import timedelta
from uuid import UUID

import pytest

from app import notifications, offline
from app.core import config
from app.core.time import utcnow
from app.database import SessionLocal
from app.models import AnalysisReport, Machine, Metric, NotificationEvent


@pytest.fixture
def outbox(monkeypatch):
    """Record webhook deliveries instead of using the network."""
    sent = []
    monkeypatch.setattr(notifications, "_post_json", lambda url, body: sent.append(body))
    return sent


@pytest.fixture
def workspace(client, user_factory, machine_factory):
    user = user_factory()
    machine = machine_factory(user, activate=True)
    response = client.post(
        "/notification-channels",
        headers=user["headers"],
        json={"type": "webhook", "name": "Ops", "destination": "http://127.0.0.1:9/secret-token"},
    )
    assert response.status_code == 201, response.text
    return {
        "user": user["headers"],
        "agent": machine["headers"],
        "id": machine["machine"]["id"],
        "channel": response.json(),
    }


def age_heartbeat(machine_id, seconds):
    with SessionLocal() as db:
        db.get(Machine, UUID(machine_id)).last_seen_at = utcnow() - timedelta(seconds=seconds)
        db.commit()


def health(client, workspace, running=True):
    response = client.post(
        "/services/health", headers=workspace["agent"], json={"service_name": "api", "running": running}
    )
    assert response.status_code == 200, response.text
    return response.json()


def analyze(client, workspace, cpu=99, memory=99):
    metric = {"service_name": "api", "cpu": cpu, "memory": memory}
    assert client.post("/metrics", headers=workspace["agent"], json=metric).status_code == 200
    response = client.post("/analysis/run", headers=workspace["agent"], json={"service_name": "api"})
    assert response.status_code == 200, response.text
    return response.json()


def events_of(sent):
    return [item["event"] for item in sent]


def test_offline_machine_opens_one_incident_and_recovers(client, workspace, outbox):
    def status():
        return client.get("/machines", headers=workspace["user"]).json()[0]["connection_status"]

    assert status() == "online"
    age_heartbeat(workspace["id"], config.OFFLINE_AFTER_SECONDS / 2 + 5)
    assert status() == "stale"
    age_heartbeat(workspace["id"], config.OFFLINE_AFTER_SECONDS + 5)
    assert status() == "offline"

    offline.check_offline_machines()
    offline.check_offline_machines()
    notifications.deliver_pending()
    incidents = client.get("/incidents", headers=workspace["user"]).json()
    assert [(item["source"], item["status"]) for item in incidents] == [("offline", "open")]
    assert events_of(outbox) == ["incident.opened"]

    health(client, workspace)
    assert status() == "online"
    assert client.get("/incidents", headers=workspace["user"]).json()[0]["status"] == "resolved"
    assert events_of(outbox) == ["incident.opened", "incident.resolved"]


def test_new_machine_is_not_reported_offline(client, user_factory, machine_factory):
    user = user_factory()
    machine_factory(user)
    offline.check_offline_machines()
    assert client.get("/machines", headers=user["headers"]).json()[0]["connection_status"] == "never_connected"
    assert client.get("/incidents", headers=user["headers"]).json() == []


def test_healthy_ping_does_not_close_analysis_incident(client, workspace, outbox):
    first = analyze(client, workspace)
    assert health(client, workspace)["status"] == first["risk_level"] == "warning"
    second = analyze(client, workspace)
    assert second["incident_id"] == first["incident_id"]
    assert second["report_id"] == first["report_id"]
    assert events_of(outbox) == ["incident.opened"]

    with SessionLocal() as db:
        db.query(Metric).filter(Metric.machine_id == UUID(workspace["id"])).delete()
        db.commit()
    recovered = analyze(client, workspace, cpu=5, memory=5)
    assert recovered["risk_level"] == "healthy"
    assert recovered["report_id"] != first["report_id"]
    assert client.get("/services", headers=workspace["user"]).json()[0]["status"] == "healthy"
    assert events_of(outbox) == ["incident.opened", "incident.resolved"]


def test_report_is_stored_again_after_cooldown(client, workspace, outbox):
    first = analyze(client, workspace)
    with SessionLocal() as db:
        report = db.get(AnalysisReport, first["report_id"])
        report.created_at = utcnow() - timedelta(minutes=config.REPORT_COOLDOWN_MINUTES + 1)
        db.commit()
    assert analyze(client, workspace)["report_id"] != first["report_id"]


def test_timeline_notes_and_status_changes(client, workspace, outbox, user_factory):
    incident_id = health(client, workspace, running=False)["incident_id"]
    base = f"/incidents/{incident_id}"
    assert client.post(f"{base}/notes", headers=workspace["user"], json={"message": " Restarting "}).status_code == 201
    assert client.post(f"{base}/notes", headers=workspace["user"], json={"message": "  "}).status_code == 422
    for _ in range(2):
        response = client.patch(f"{base}/status", headers=workspace["user"], json={"status": "resolved"})
        assert response.status_code == 200

    events = client.get(f"{base}/context", headers=workspace["user"]).json()["events"]
    assert [item["kind"] for item in events] == ["opened", "note", "status"]
    assert events[1]["message"] == "Restarting"
    assert events[1]["actor"]

    other = user_factory()
    assert client.post(f"{base}/notes", headers=other["headers"], json={"message": "x"}).status_code == 404


def test_maintenance_window_silences_incidents(client, workspace, outbox, user_factory):
    body = {
        "machine_id": workspace["id"],
        "reason": "Upgrade",
        "ends_at": (utcnow() + timedelta(hours=1)).isoformat(),
    }
    assert client.post("/maintenance-windows", headers=user_factory()["headers"], json=body).status_code == 404
    past = {**body, "ends_at": (utcnow() - timedelta(hours=1)).isoformat()}
    assert client.post("/maintenance-windows", headers=workspace["user"], json=past).status_code == 422
    window = client.post("/maintenance-windows", headers=workspace["user"], json=body)
    assert window.status_code == 201, window.text

    assert "incident_id" not in health(client, workspace, running=False)
    age_heartbeat(workspace["id"], config.OFFLINE_AFTER_SECONDS + 5)
    offline.check_offline_machines()
    assert client.get("/incidents", headers=workspace["user"]).json() == []

    path = f"/maintenance-windows/{window.json()['id']}"
    assert client.delete(path, headers=workspace["user"]).status_code == 204
    assert "incident_id" in health(client, workspace, running=False)
    assert events_of(outbox) == ["incident.opened"]


def test_failed_delivery_retries_then_succeeds(client, workspace, monkeypatch):
    def fail(url, body):
        raise notifications.DeliveryError("Webhook returned HTTP 503")

    monkeypatch.setattr(notifications, "_post_json", fail)
    health(client, workspace, running=False)
    [event] = client.get("/notifications", headers=workspace["user"]).json()
    assert (event["state"], event["attempts"], event["error"]) == ("pending", 1, "Webhook returned HTTP 503")

    sent = []
    monkeypatch.setattr(notifications, "_post_json", lambda url, body: sent.append(body))
    notifications.deliver_pending()
    assert sent == []  # backoff has not passed yet
    with SessionLocal() as db:
        db.get(NotificationEvent, event["id"]).next_attempt_at = utcnow() - timedelta(seconds=1)
        db.commit()
    notifications.deliver_pending()
    notifications.deliver_pending()
    assert len(sent) == 1
    [event] = client.get("/notifications", headers=workspace["user"]).json()
    assert (event["state"], event["error"]) == ("sent", None)


def test_channels_hide_secrets_and_validate(client, workspace, outbox, user_factory):
    assert "secret-token" not in client.get("/notification-channels", headers=workspace["user"]).text
    path = f"/notification-channels/{workspace['channel']['id']}"
    assert client.post(f"{path}/test", headers=workspace["user"]).json()["state"] == "sent"
    assert events_of(outbox) == ["test"]

    other = user_factory()["headers"]
    assert client.post(f"{path}/test", headers=other).status_code == 404
    assert client.delete(path, headers=other).status_code == 404

    for kind, destination in [
        ("slack", "https://example.com/x"),
        ("discord", "https://discord.com/other"),
        ("webhook", "file:///etc/passwd"),
        ("email", "not-an-email"),
    ]:
        body = {"type": kind, "name": "Bad", "destination": destination}
        assert client.post("/notification-channels", headers=workspace["user"], json=body).status_code == 422

    assert client.patch(path, headers=workspace["user"], json={"enabled": False}).json()["enabled"] is False
    health(client, workspace, running=False)
    assert events_of(outbox) == ["test"]
    assert client.delete(path, headers=workspace["user"]).status_code == 204


def test_private_webhook_hosts_are_blocked(monkeypatch):
    monkeypatch.setattr(config, "ALLOW_PRIVATE_WEBHOOKS", False)
    with pytest.raises(notifications.DeliveryError, match="private address"):
        notifications._post_json("https://127.0.0.1/hook", {})
    with pytest.raises(ValueError, match="https"):
        notifications.validate_webhook_url("webhook", "http://example.com/hook")


def test_metric_history_buckets_and_network_rate(client, workspace, user_factory):
    machine_id = UUID(workspace["id"])
    minute = utcnow().replace(second=0, microsecond=0)
    samples = [(3, 0, 10, 6000), (3, 30, 30, 12000), (2, 0, 50, 18000), (1, 0, 20, 500)]
    with SessionLocal() as db:
        machine = db.get(Machine, machine_id)
        for minutes, second, cpu, received in samples:
            db.add(
                Metric(
                    user_id=machine.created_by_user_id,
                    organization_id=machine.organization_id,
                    machine_id=machine_id,
                    service_name="api",
                    cpu=cpu,
                    memory=40,
                    network_recv=received,
                    created_at=minute - timedelta(minutes=minutes) + timedelta(seconds=second),
                )
            )
        db.commit()

    history = client.get(f"/metrics/history?range=1h&machine_id={machine_id}", headers=workspace["user"]).json()
    points = history["points"]
    assert [(item["cpu_avg"], item["cpu_max"], item["samples"]) for item in points] == [
        (20, 30, 2),
        (50, 50, 1),
        (20, 20, 1),
    ]
    # 6000 bytes in the 30 seconds between samples, then a reboot reset the counter.
    assert [item["network_in"] for item in points] == [None, 200, None]
    assert points[0]["disk_avg"] is None

    activity = client.get("/machines/activity", headers=workspace["user"]).json()["machines"][workspace["id"]]
    assert len(activity) == 60
    assert activity[-4:-1] == [40, 50, 40]

    other = user_factory()["headers"]
    assert client.get("/metrics/history", headers=other).json()["points"] == []
    assert client.get(f"/metrics/history?machine_id={machine_id}", headers=other).status_code == 404
    assert client.get("/metrics/history?range=2y", headers=other).status_code == 422


def test_search_escapes_wildcards_and_is_scoped(client, workspace, user_factory):
    for message in ("disk 100% full", "disk 1000 files"):
        body = {"service_name": "api", "level": "error", "message": message}
        assert client.post("/logs", headers=workspace["agent"], json=body).status_code == 200
    result = client.get("/search", params={"q": "100%"}, headers=workspace["user"]).json()
    assert [item["message"] for item in result["logs"]] == ["disk 100% full"]
    assert len(client.get("/logs", params={"q": "DISK"}, headers=workspace["user"]).json()) == 2
    assert client.get("/search", params={"q": "disk"}, headers=user_factory()["headers"]).json()["logs"] == []


def test_request_limits_and_security_headers(client, workspace, monkeypatch):
    big = {"service_name": "api", "level": "info", "message": "x" * (config.MAX_BODY_BYTES + 1)}
    assert client.post("/logs", headers=workspace["agent"], json=big).status_code == 413

    monkeypatch.setattr(config, "RATE_LIMIT_PER_MINUTE", 1)
    headers = {"Origin": "http://localhost:3000", "X-Machine-Key": "limit-test"}
    limited = [client.get("/agent/verify", headers=headers) for _ in range(3)][-1]
    assert limited.status_code == 429
    assert limited.headers["access-control-allow-origin"] == "http://localhost:3000"
    assert limited.headers["x-content-type-options"] == "nosniff"
    assert client.get("/health").status_code == 200
