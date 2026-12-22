"""Runbooks, incident export, and the public status page."""

import pytest

from app import models, notifications

RUNBOOK = "Restart it first.\n- [ ] Check the disk\n* [ ] Restart nginx\nSee https://wiki.example.com"


@pytest.fixture
def broken(client, user_factory, machine_factory):
    """A service with a runbook and an open incident."""
    owner = user_factory()
    agent = machine_factory(owner, name="secret-host", activate=True)
    down = {"service_name": "nginx", "running": False}
    service_id = client.post("/services/health", json={**down, "running": True}, headers=agent["headers"]).json()["service_id"]
    saved = client.put(f"/services/{service_id}/runbook", json={"text": RUNBOOK}, headers=owner["headers"])
    assert saved.status_code == 200, saved.text
    incident_id = client.post("/services/health", json=down, headers=agent["headers"]).json()["incident_id"]
    return {"owner": owner, "agent": agent, "service_id": service_id, "incident_id": incident_id}


def invite(client, owner, person, role):
    workspace_id = client.get("/organizations/current", headers=owner["headers"]).json()["id"]
    token = client.post(
        "/organizations/current/invitations", json={"email": person["email"], "role": role}, headers=owner["headers"]
    ).json()["token"]
    client.post("/invitations/accept", json={"token": token}, headers=person["headers"])
    return {**person["headers"], "X-Workspace-Id": workspace_id}


def test_runbook_steps_are_checked_off_in_the_incident(client, broken, user_factory):
    headers = broken["owner"]["headers"]
    path = f"/incidents/{broken['incident_id']}"
    context = client.get(f"{path}/context", headers=headers).json()
    assert context["steps"] == ["Check the disk", "Restart nginx"]
    assert context["runbook"].startswith("Restart it first.")

    def check(step, done, using=headers):
        return client.put(f"{path}/steps", json={"step": step, "done": done}, headers=using)

    assert check("Check the disk", True).json() == {"done_steps": ["Check the disk"]}
    assert check("Check the disk", True).json() == {"done_steps": ["Check the disk"]}
    assert check("Restart nginx", True).json() == {"done_steps": ["Check the disk", "Restart nginx"]}
    assert check("Check the disk", False).json() == {"done_steps": ["Restart nginx"]}
    assert check("Something else", True).status_code == 404
    events = client.get(f"{path}/context", headers=headers).json()["events"]
    assert [item["message"] for item in events if item["kind"] == "step"] == [
        "Done: Check the disk", "Done: Restart nginx", "Not done after all: Check the disk",
    ]
    viewer = invite(client, broken["owner"], user_factory(), "viewer")
    assert check("Check the disk", True, viewer).status_code == 403
    runbook = f"/services/{broken['service_id']}/runbook"
    assert client.put(runbook, json={"text": "x"}, headers=viewer).status_code == 403
    assert client.put(runbook, json={"text": "x"}, headers=user_factory()["headers"]).status_code == 404


def test_alerts_carry_the_runbook(client, broken, monkeypatch):
    sent = []
    monkeypatch.setattr(notifications, "_post_json", lambda url, body: sent.append(body))
    headers = broken["owner"]["headers"]
    for kind, url in (("webhook", "http://127.0.0.1:9/x"), ("discord", "https://discord.com/api/webhooks/1/x")):
        channel = {"type": kind, "name": kind, "destination": url}
        assert client.post("/notification-channels", json=channel, headers=headers).status_code == 201
    health = {"service_name": "nginx", "running": True}
    client.post("/services/health", json=health, headers=broken["agent"]["headers"])
    client.post("/services/health", json={**health, "running": False}, headers=broken["agent"]["headers"])
    notifications.deliver_pending()
    opened = next(item for item in sent if item.get("event") == "incident.opened")
    assert opened["runbook"] == RUNBOOK
    assert "runbook" not in next(item for item in sent if item.get("event") == "incident.resolved")
    assert any("Runbook:\nRestart it first." in item.get("content", "") for item in sent)


def test_export_is_complete_and_safe(client, broken, user_factory):
    headers = broken["owner"]["headers"]
    path = f"/incidents/{broken['incident_id']}"
    agent = broken["agent"]["headers"]
    client.post("/metrics", json={"service_name": "nginx", "cpu": 40, "memory": 60}, headers=agent)
    client.post("/logs", json={"service_name": "nginx", "level": "error", "message": "``` # not a heading"}, headers=agent)
    client.post(f"{path}/notes", json={"message": "<img src=x>\n# Fake heading"}, headers=headers)
    client.put(f"{path}/steps", json={"step": "Check the disk", "done": True}, headers=headers)
    client.patch(f"{path}/status", json={"status": "resolved"}, headers=headers)
    exported = client.get(f"{path}/export", headers=headers).json()
    text = exported["markdown"]
    assert exported["filename"] == f"incident-{broken['incident_id']}.md"
    assert text.startswith(f"# Incident {broken['incident_id']}: nginx is not running")
    assert "- **Service:** nginx on secret-host" in text
    assert "- [x] Check the disk" in text and "- [ ] Restart nginx" in text
    assert "| CPU | 40.0% | 40.0% | 40.0% |" in text
    assert "````text" in text  # the fence is longer than the one inside the log
    assert "\\<img src=x\\> \\# Fake heading" in text
    assert "## What we change" in text
    assert client.get(f"{path}/export", headers=user_factory()["headers"]).status_code == 404


def test_public_page_shows_only_what_was_published(client, broken, user_factory):
    headers = broken["owner"]["headers"]
    path = f"/incidents/{broken['incident_id']}/notes"
    client.post(path, json={"message": "secret-host lost its disk"}, headers=headers)
    client.post(path, json={"message": "We are working on it.", "public": True}, headers=headers)
    other = client.post("/services/health", json={"service_name": "internal-db", "running": False}, headers=broken["agent"]["headers"])
    assert other.status_code == 200

    page = {"title": "Acme status", "slug": "acme-status", "enabled": True, "services": [{"id": broken["service_id"], "name": "Website"}]}
    assert client.get("/public/status/acme-status").status_code == 404
    saved = client.put("/status-page", json=page, headers=headers)
    assert saved.status_code == 200, saved.text
    response = client.get("/public/status/acme-status")
    body = response.json()
    assert body["title"] == "Acme status"
    assert body["services"] == [{"name": "Website", "status": "outage", "uptime_7d": None}]
    assert len(body["incidents"]) == 1
    assert [item["message"] for item in body["incidents"][0]["updates"]] == ["We are working on it."]
    for private in ("secret-host", "nginx", "internal-db", broken["owner"]["email"], "machine", "organization"):
        assert private not in response.text, private

    # Turning it off works at once, although answers are kept for a few seconds.
    client.put("/status-page", json={**page, "enabled": False}, headers=headers)
    assert client.get("/public/status/acme-status").status_code == 404


def test_status_page_settings(client, broken, user_factory):
    headers = broken["owner"]["headers"]
    service = {"id": broken["service_id"], "name": "Website"}
    page = {"title": "T", "slug": "taken-name", "enabled": True, "services": [service]}
    assert client.put("/status-page", json=page, headers=headers).status_code == 200
    # An empty address becomes one that cannot be guessed.
    hidden = client.put("/status-page", json={**page, "slug": ""}, headers=headers).json()
    assert len(hidden["slug"]) == 24
    assert client.put("/status-page", json=page, headers=headers).status_code == 200

    stranger = user_factory()
    # The workspace is named after an email address, which must not be suggested for a public page.
    assert client.get("/status-page", headers=stranger["headers"]).json()["title"] == "Service status"
    nothing = {"title": "T", "slug": "taken-name", "enabled": False, "services": []}
    assert client.put("/status-page", json=nothing, headers=stranger["headers"]).status_code == 409
    assert client.put("/status-page", json={**nothing, "slug": "mine", "services": [service]}, headers=stranger["headers"]).status_code == 404
    assert client.put("/status-page", json={**nothing, "slug": "mine", "enabled": True}, headers=stranger["headers"]).status_code == 409
    for slug in ("ab", "-ab", "a b c", "a/b", "ä-status"):
        assert client.put("/status-page", json={**page, "slug": slug}, headers=headers).status_code == 422, slug
    member = invite(client, broken["owner"], user_factory(), "member")
    assert client.put("/status-page", json=page, headers=member).status_code == 403


def test_public_page_does_not_claim_that_silent_machines_work(client, broken, monkeypatch):
    from app import service_routes

    client.post("/services/health", json={"service_name": "nginx", "running": True}, headers=broken["agent"]["headers"])
    page = {"title": "T", "slug": "silent-page", "enabled": True, "services": [{"id": broken["service_id"], "name": "Website"}]}
    client.put("/status-page", json=page, headers=broken["owner"]["headers"])
    monkeypatch.setattr(service_routes, "PUBLIC_CACHE_SECONDS", 0)

    def status():
        return client.get("/public/status/silent-page").json()["services"][0]["status"]

    assert status() == "operational"
    monkeypatch.setattr(service_routes, "connection_status", lambda machine: "offline")
    assert status() == "unknown"


def test_evidence_uses_the_same_clock_as_incidents():
    """The database clock can run ahead, which would push the last logs past the end of the incident."""
    for model in (models.Incident, models.Metric, models.LogEntry, models.AnalysisReport):
        assert model.__table__.c.created_at.default is not None, model.__name__
