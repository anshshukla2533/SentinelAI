from datetime import timedelta

import pytest

from app.core.time import utcnow
from app.database import SessionLocal
from app.models import Metric


@pytest.fixture
def machine(client, user_factory, machine_factory):
    user = user_factory()
    return {"user": user, "agent": machine_factory(user, activate=True)["headers"]}


def service_named(client, machine, name):
    services = client.get("/services", headers=machine["user"]["headers"]).json()
    return next(item for item in services if item["name"] == name)


def set_limits(client, machine, service_id, **limits):
    return client.put(f"/services/{service_id}/limits", json=limits, headers=machine["user"]["headers"])


def health(client, machine, cpu):
    payload = {"service_name": "worker", "running": True, "process_cpu": cpu, "process_memory": 10}
    return client.post("/services/health", json=payload, headers=machine["agent"]).json()


def analyse(client, machine, cpu=20.0, memory=20.0, disk=20.0):
    metric = {"service_name": "host", "cpu": cpu, "memory": memory, "disk": disk}
    assert client.post("/metrics", json=metric, headers=machine["agent"]).status_code == 200
    response = client.post("/analysis/run", json={"service_name": "host"}, headers=machine["agent"])
    assert response.status_code == 200, response.text
    return response.json()


def test_health_limit_changes_when_an_incident_opens(client, machine):
    assert health(client, machine, 60)["status"] == "healthy"
    service = service_named(client, machine, "worker")
    assert service["limits"]["cpu_limit"] == 90

    assert set_limits(client, machine, service["id"], cpu_limit=50).json()["cpu_limit"] == 50
    opened = health(client, machine, 60)
    assert opened["status"] == "warning" and opened["incident_id"]

    # 100 turns the check off, so even a full CPU closes the incident.
    set_limits(client, machine, service["id"], cpu_limit=100)
    closed = health(client, machine, 100)
    assert closed["status"] == "healthy"
    assert closed["resolved_incident_ids"] == [opened["incident_id"]]

    # Leaving a value out restores its default.
    set_limits(client, machine, service["id"])
    assert health(client, machine, 95)["status"] == "warning"


def test_process_using_several_cores_is_accepted(client, machine):
    # psutil counts 100% per core, so a busy process on four cores reports up to 400.
    assert health(client, machine, 250)["status"] == "warning"


def test_risk_score_follows_limits(client, machine):
    before = analyse(client, machine, cpu=70, memory=70, disk=70)
    assert before["risk_score"] == 0
    service_id = service_named(client, machine, "host")["id"]

    set_limits(client, machine, service_id, cpu_limit=60, memory_limit=60, disk_limit=60)
    after = analyse(client, machine, cpu=70, memory=70, disk=70)
    assert after["risk_level"] == "critical"
    assert "CPU is high at 70.0% (limit 60%)" in after["summary"]

    set_limits(client, machine, service_id, cpu_limit=100, memory_limit=100, disk_limit=100)
    assert analyse(client, machine, cpu=100, memory=100, disk=100)["risk_score"] == 0


def test_ignored_errors_and_forecast_window(client, machine):
    analyse(client, machine)
    service_id = service_named(client, machine, "host")["id"]
    for index in range(3):
        log = {"service_name": "host", "level": "error", "message": f"failed {index}"}
        assert client.post("/logs", json=log, headers=machine["agent"]).status_code == 200
    with SessionLocal() as db:
        first = db.query(Metric).filter(Metric.service_name == "host").order_by(Metric.id.desc()).first()
        first.created_at = utcnow() - timedelta(minutes=10)
        db.commit()
    # Disk rises between samples, which forecasts a full disk very soon.
    rising = analyse(client, machine, disk=40)
    assert "error or critical logs" in rising["summary"] and "Disk is rising" in rising["summary"]

    set_limits(client, machine, service_id, ignored_errors=3, forecast_hours=0)
    quiet = analyse(client, machine, disk=60)
    assert quiet["risk_score"] == 0, quiet["summary"]
    set_limits(client, machine, service_id, ignored_errors=2, forecast_hours=0)
    assert analyse(client, machine, disk=60)["risk_score"] == 10


def test_limits_access_and_validation(client, machine, user_factory):
    health(client, machine, 10)
    service = service_named(client, machine, "worker")
    path = f"/services/{service['id']}"
    detail = client.get(path, headers=machine["user"]["headers"]).json()
    assert detail["default_limits"]["forecast_hours"] == 168

    for bad in ({"cpu_limit": 5}, {"memory_limit": 101}, {"ignored_errors": -1}, {"forecast_hours": 169}):
        assert set_limits(client, machine, service["id"], **bad).status_code == 422, bad
    set_limits(client, machine, service["id"], cpu_limit=70)
    # Changing settings must not make a silent service look alive.
    assert client.get(path, headers=machine["user"]["headers"]).json()["last_seen_at"] == detail["last_seen_at"]

    stranger = user_factory()
    assert client.get(path, headers=stranger["headers"]).status_code == 404
    assert client.put(f"{path}/limits", json={}, headers=stranger["headers"]).status_code == 404

    member = user_factory()
    workspace = client.get("/organizations/current", headers=machine["user"]["headers"]).json()["id"]
    invitation = client.post(
        "/organizations/current/invitations", json={"email": member["email"]}, headers=machine["user"]["headers"]
    ).json()
    client.post("/invitations/accept", json={"token": invitation["token"]}, headers=member["headers"])
    headers = {**member["headers"], "X-Workspace-Id": workspace}
    assert client.get(path, headers=headers).status_code == 200
    assert client.put(f"{path}/limits", json={}, headers=headers).status_code == 403


def test_incidents_can_be_filtered_by_service(client, machine):
    health(client, machine, 95)
    client.post("/services/health", json={"service_name": "other", "running": False}, headers=machine["agent"])
    service = service_named(client, machine, "worker")
    found = client.get(f"/incidents?service_id={service['id']}", headers=machine["user"]["headers"]).json()
    assert [item["service_name"] for item in found] == ["worker"]


def test_memory_forecast_gives_memory_advice(client, machine):
    analyse(client, machine, memory=70)
    with SessionLocal() as db:
        first = db.query(Metric).filter(Metric.service_name == "host").order_by(Metric.id.desc()).first()
        first.created_at = utcnow() - timedelta(minutes=10)
        db.commit()
    report = analyse(client, machine, memory=95)
    assert report["predicted_failure"] == "memory saturation"
    assert "memory" in report["prevention_steps"]
