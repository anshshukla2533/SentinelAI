from datetime import timedelta

import pytest

from app import digest, notifications, uptime, webpush
from app.core import config
from app.core.time import as_utc, utcnow
from app.database import Base, SessionLocal
from app.machine_routes import current_agent_version
from app.models import NotificationChannel


@pytest.fixture
def join(client):
    def _join(owner, person, role="member"):
        workspace_id = client.get("/organizations/current", headers=owner["headers"]).json()["id"]
        invitation = client.post(
            "/organizations/current/invitations", json={"email": person["email"], "role": role}, headers=owner["headers"]
        ).json()
        accepted = client.post("/invitations/accept", json={"token": invitation["token"]}, headers=person["headers"])
        assert accepted.status_code == 200, accepted.text
        return {**person["headers"], "X-Workspace-Id": workspace_id}

    return _join


def fail_service(client, agent, name="api"):
    response = client.post("/services/health", json={"service_name": name, "running": False}, headers=agent["headers"])
    return response.json()["incident_id"]


def test_transferred_workspace_stays_transferred(client, user_factory, join):
    owner, heir = user_factory(), user_factory()
    heir_headers = join(owner, heir)
    workspace_id = heir_headers["X-Workspace-Id"]
    path = "/organizations/current/owner"
    assert client.post(path, json={"user_id": owner["profile"]["id"]}, headers=heir_headers).status_code == 403
    assert client.post(path, json={"user_id": 999999}, headers=owner["headers"]).status_code == 404
    done = client.post(path, json={"user_id": heir["profile"]["id"]}, headers=owner["headers"])
    assert done.status_code == 200, done.text

    members = client.get("/organizations/current/members", headers=heir_headers).json()
    assert sorted(item["role"] for item in members) == ["admin", "owner"]
    # The former owner leaves. Signing in again must not bring them back.
    old_id = owner["profile"]["id"]
    assert client.delete(f"/organizations/current/members/{old_id}", headers=owner["headers"]).status_code == 204
    current = client.get("/organizations/current", headers=owner["headers"]).json()
    assert current["id"] != workspace_id and current["role"] == "owner"
    outside = {**owner["headers"], "X-Workspace-Id": workspace_id}
    assert client.get("/machines", headers=outside).status_code == 403


def test_create_and_delete_workspace(client, user_factory, machine_factory, join, monkeypatch):
    owner, member, neighbour = user_factory(), user_factory(), user_factory()
    kept = machine_factory(neighbour, activate=True)
    fail_service(client, kept)
    created = client.post("/organizations", json={"name": " Staging "}, headers=owner["headers"]).json()
    assert created["name"] == "Staging" and created["role"] == "owner"
    headers = {**owner["headers"], "X-Workspace-Id": created["id"]}
    member_headers = join({**owner, "headers": headers}, member)

    # Fill every table that belongs to a workspace.
    issued = client.post("/machines", json={"name": "m", "hostname": "h"}, headers=headers).json()
    agent = {"headers": {"X-Machine-Key": issued["machine_api_key"]}}
    channel = {"type": "webhook", "name": "Ops", "destination": "http://127.0.0.1:9/x"}
    assert client.post("/notification-channels", json=channel, headers=headers).status_code == 201
    fail_service(client, agent)
    client.post("/metrics", json={"service_name": "h", "cpu": 95, "memory": 95}, headers=agent["headers"])
    client.post("/logs", json={"service_name": "h", "level": "error", "message": "x"}, headers=agent["headers"])
    client.post("/analysis/run", json={"service_name": "h"}, headers=agent["headers"])
    client.post("/organizations/current/invitations", json={"email": "late@test.local"}, headers=headers)
    window = {"machine_id": issued["machine"]["id"], "reason": "r", "ends_at": (utcnow() + timedelta(hours=1)).isoformat()}
    service_id = client.get("/services", headers=headers).json()[0]["id"]
    client.put(f"/services/{service_id}/uptime", json={"url": "tcp://127.0.0.1:1"}, headers=headers)
    uptime.run_uptime_checks()
    page = {"title": "S", "enabled": True, "services": [{"id": service_id, "name": "S"}]}
    assert client.put("/status-page", json=page, headers=headers).status_code == 200
    assert client.post("/maintenance-windows", json=window, headers=headers).status_code == 201
    view = {"path": "/dashboard/logs", "name": "Errors", "search": "level=error"}
    assert client.post("/views", json=view, headers=headers).status_code == 201
    assert client.post("/api-tokens", json={"name": "t"}, headers=headers).status_code == 201
    other_id = client.post("/services/health", json={"service_name": "z", "running": True}, headers=agent["headers"]).json()["service_id"]
    needs = {"service_ids": [other_id]}
    assert client.put(f"/services/{service_id}/dependencies", json=needs, headers=headers).status_code == 200
    vapid = webpush.private_key(webpush.b64encode((7).to_bytes(32, "big")))
    keys = {"p256dh": webpush.b64encode(webpush.public_bytes(vapid)), "auth": webpush.b64encode(b"0" * 16)}
    monkeypatch.setattr(config, "VAPID_PRIVATE_KEY", "set")
    device = {"endpoint": "https://push.example.com/x", "keys": keys, "label": "Phone"}
    assert client.post("/push/devices", json=device, headers=headers).status_code == 201
    monkeypatch.setattr(config, "VAPID_PRIVATE_KEY", "")

    def rows():
        with SessionLocal() as db:
            return {
                table.name: db.execute(table.select().where(table.c.org_id == created["id"])).fetchall()
                for table in Base.metadata.tables.values()
                if "org_id" in table.c
            }

    assert [name for name, found in rows().items() if not found] == []

    def remove(name, using):
        return client.request("DELETE", "/organizations/current", json={"name": name}, headers=using).status_code

    assert remove("Staging", member_headers) == 403
    assert remove("staging", headers) == 409
    assert remove("Staging", headers) == 204
    assert [name for name, found in rows().items() if found] == []
    assert client.get("/machines", headers=headers).status_code == 403
    sent = client.post("/metrics", json={"service_name": "h", "cpu": 1, "memory": 1}, headers=agent["headers"])
    assert sent.status_code == 401
    # Other workspaces are untouched.
    assert len(client.get("/incidents", headers=neighbour["headers"]).json()) == 1


def test_deleting_the_last_workspace_leaves_an_empty_one(client, user_factory):
    user = user_factory()
    before = client.get("/organizations/current", headers=user["headers"]).json()
    gone = client.request("DELETE", "/organizations/current", json={"name": before["name"]}, headers=user["headers"])
    assert gone.status_code == 204
    after = client.get("/organizations", headers=user["headers"]).json()
    assert len(after) == 1 and after[0]["role"] == "owner"


def test_viewers_can_read_but_not_change(client, user_factory, machine_factory, join):
    owner, viewer = user_factory(), user_factory()
    agent = machine_factory(owner, activate=True)
    headers = join(owner, viewer, "viewer")
    incident_id = fail_service(client, agent)
    for path in ("/machines", "/services", "/incidents", f"/incidents/{incident_id}/context", "/logs", "/reports"):
        assert client.get(path, headers=headers).status_code == 200, path
    for method, path, body in [
        ("PATCH", f"/incidents/{incident_id}/status", {"status": "resolved"}),
        ("POST", f"/incidents/{incident_id}/notes", {"message": "hi"}),
        ("PUT", f"/incidents/{incident_id}/assignee", {"user_id": None}),
        ("POST", "/reports/1/notification/sent", None),
        ("POST", "/machines", {"name": "n", "hostname": "h"}),
        ("GET", "/organizations/current/audit", None),
    ]:
        assert client.request(method, path, json=body, headers=headers).status_code == 403, path

    viewer_id = viewer["profile"]["id"]
    assignee = f"/incidents/{incident_id}/assignee"
    assert client.put(assignee, json={"user_id": viewer_id}, headers=owner["headers"]).status_code == 409
    role = f"/organizations/current/members/{viewer_id}"
    client.patch(role, json={"role": "member"}, headers=owner["headers"])
    assert client.put(assignee, json={"user_id": viewer_id}, headers=owner["headers"]).status_code == 200
    # Becoming a viewer hands open incidents back.
    client.patch(role, json={"role": "viewer"}, headers=owner["headers"])
    incident = client.get(f"/incidents/{incident_id}", headers=owner["headers"]).json()
    assert incident["assignee_user_id"] is None


def test_audit_log_names_who_did_what(client, user_factory, machine_factory, join):
    owner, admin = user_factory(), user_factory()
    machine = machine_factory(owner, activate=True)
    headers = join(owner, admin, "admin")
    client.post(f"/machines/{machine['machine']['id']}/rotate-key", headers=headers)
    channel = {"type": "webhook", "name": "Ops", "destination": "http://127.0.0.1:9/secret-token"}
    client.post("/notification-channels", json=channel, headers=headers)
    # A change that was refused leaves no entry.
    client.post("/machines", json={"name": machine["machine"]["name"], "hostname": machine["machine"]["hostname"]}, headers=headers)
    events = client.get("/organizations/current/audit", headers=headers).json()
    messages = [(item["actor"], item["message"]) for item in events]
    assert messages[0] == (admin["email"], "Added webhook channel Ops")
    assert messages[1] == (admin["email"], f"Issued a new code for {machine['machine']['name']}")
    assert (admin["email"], "Joined as admin") in messages
    assert (owner["email"], f"Invited {admin['email']} as admin") in messages
    assert "secret-token" not in str(events)
    assert client.get("/organizations/current/audit", headers=admin["headers"]).json() == []


def test_agent_versions(client, user_factory, machine_factory):
    owner = user_factory()
    agent = machine_factory(owner, activate=True)

    def seen():
        return client.get("/machines", headers=owner["headers"]).json()[0]

    assert (seen()["agent_version"], seen()["agent_outdated"]) == (None, True)
    version = current_agent_version()
    assert version
    client.get("/agent/verify", headers={**agent["headers"], "X-Agent-Version": version})
    assert (seen()["agent_version"], seen()["agent_outdated"]) == (version, False)
    client.get("/agent/verify", headers={**agent["headers"], "X-Agent-Version": "<b>bad</b>"})
    assert seen()["agent_version"] == version


def test_logs_link_to_the_incident_of_that_moment(client, user_factory, machine_factory):
    owner = user_factory()
    agent = machine_factory(owner, activate=True)

    def write(service, message):
        client.post("/logs", json={"service_name": service, "level": "error", "message": message}, headers=agent["headers"])

    write("api", "before")
    with SessionLocal() as db:
        from app.models import LogEntry

        log = db.query(LogEntry).order_by(LogEntry.id.desc()).first()
        log.created_at = utcnow() - timedelta(hours=1)
        db.commit()
    incident_id = fail_service(client, agent)
    with SessionLocal() as db:
        from app.models import Incident

        db.get(Incident, incident_id).created_at = utcnow() - timedelta(minutes=5)
        db.commit()
    write("api", "during")
    write("other", "elsewhere")
    logs = {item["message"]: item["incident_id"] for item in client.get("/logs", headers=owner["headers"]).json()}
    assert logs == {"before": None, "during": incident_id, "elsewhere": None}


def test_daily_summary_is_sent_once_a_day(client, user_factory, machine_factory, monkeypatch):
    sent = []
    monkeypatch.setattr(notifications, "_post_json", lambda url, body: sent.append(body))
    owner = user_factory()
    agent = machine_factory(owner, activate=True)
    channel = {
        "type": "webhook", "name": "Ops", "destination": "http://127.0.0.1:9/x", "min_severity": "critical",
        "events": ["acknowledged"], "daily_digest": True,
    }
    channel_id = client.post("/notification-channels", json=channel, headers=owner["headers"]).json()["id"]
    fail_service(client, agent)
    assert digest.queue_daily_digests() == 0  # the first one comes a day later

    def last(value=None):
        with SessionLocal() as db:
            row = db.get(NotificationChannel, channel_id)
            if value:
                row.last_digest_at = value
                db.commit()
            return as_utc(row.last_digest_at)

    planned = utcnow() - timedelta(hours=25)
    last(planned)
    assert digest.queue_daily_digests() == 1
    assert digest.queue_daily_digests() == 0
    assert abs(last() - planned - timedelta(days=1)) < timedelta(seconds=2)  # same time of day
    notifications.deliver_pending()
    assert len(sent) == 1
    assert "1 incident opened, 0 resolved, 1 still active" in sent[0]["message"]
    assert "api is not running (critical)" in sent[0]["message"]

    # After a long outage there is one summary, not one for each missed day.
    last(utcnow() - timedelta(days=5))
    assert digest.queue_daily_digests() == 1
    assert digest.queue_daily_digests() == 0
    client.patch(f"/notification-channels/{channel_id}", json={"daily_digest": False}, headers=owner["headers"])
    last(utcnow() - timedelta(days=5))
    assert digest.queue_daily_digests() == 0
