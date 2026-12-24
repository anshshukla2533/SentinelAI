from app.database import SessionLocal
from app.models import AnalysisReport


def test_validation_incident_lifecycle_and_analysis(client, user_factory, machine_factory):
    user = user_factory()
    machine = machine_factory(user, activate=False)
    headers = machine["headers"]
    hostname = machine["machine"]["hostname"]

    assert (
        client.post(
            "/metrics",
            headers=headers,
            json={"service_name": "api", "cpu": 101, "memory": 10},
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/metrics",
            headers=headers,
            json={"service_name": "api", "cpu": 10, "memory": 20},
        ).status_code
        == 200
    )
    machines = client.get("/machines", headers=user["headers"]).json()
    assert machines[0]["status"] == "active"
    assert machines[0]["last_seen_at"] is not None

    assert (
        client.post(
            "/logs",
            headers=headers,
            json={"service_name": "api", "level": "bad", "message": "x"},
        ).status_code
        == 422
    )
    log_response = client.post(
        "/logs",
        headers=headers,
        json={
            "service_name": "api",
            "hostname": hostname,
            "level": " ERROR ",
            "message": "boom",
        },
    )
    assert log_response.status_code == 200

    unhealthy = {
        "service_name": "api",
        "hostname": hostname,
        "running": False,
        "process_cpu": None,
        "process_memory": None,
    }
    first = client.post("/services/health", headers=headers, json=unhealthy)
    assert first.status_code == 200
    first_incident = first.json()["incident_id"]

    duplicate = client.post("/services/health", headers=headers, json=unhealthy)
    assert duplicate.status_code == 200
    assert duplicate.json()["incident_id"] == first_incident

    services = client.get("/services", headers=user["headers"]).json()
    assert len(services) == 1
    assert services[0]["name"] == "api"
    assert services[0]["status"] == "critical"

    healthy = {
        "service_name": "api",
        "hostname": hostname,
        "running": True,
        "process_cpu": 10,
        "process_memory": 20,
    }
    recovered = client.post("/services/health", headers=headers, json=healthy)
    assert recovered.status_code == 200
    assert recovered.json()["status"] == "healthy"
    assert first_incident in recovered.json()["resolved_incident_ids"]

    incident = client.get(f"/incidents/{first_incident}", headers=user["headers"]).json()
    assert incident["status"] == "resolved"
    assert incident["resolved_at"] is not None

    again = client.post("/services/health", headers=headers, json=unhealthy)
    assert again.status_code == 200
    assert again.json()["incident_id"] != first_incident

    logs = client.get("/logs?level=error", headers=user["headers"]).json()
    assert len(logs) == 1
    assert logs[0]["message"] == "boom"
    assert client.get("/logs?level=invalid", headers=user["headers"]).status_code == 400

    assert (
        client.post(
            "/metrics",
            headers=headers,
            json={
                "service_name": "api",
                "hostname": hostname,
                "cpu": 95,
                "memory": 95,
                "disk": 95,
            },
        ).status_code
        == 200
    )
    analysis = client.post(
        "/analysis/run",
        headers=headers,
        json={"service_name": "api", "hostname": hostname, "window_minutes": 30},
    )
    assert analysis.status_code == 200, analysis.text
    body = analysis.json()
    assert body["risk_level"] == "critical"
    assert 80 <= body["risk_score"] <= 100
    assert body["summary"]
    assert body["recommendation"]
    assert body["prevention_steps"]

    machine_id = machine["machine"]["id"]
    assert (
        client.post(f"/machines/{machine_id}/rotate-key", headers=user["headers"]).status_code
        == 200
    )
    assert client.delete(f"/machines/{machine_id}", headers=user["headers"]).status_code == 200
    assert (
        client.post(f"/machines/{machine_id}/rotate-key", headers=user["headers"]).status_code
        == 409
    )
    reactivated = client.post(f"/machines/{machine_id}/reactivate", headers=user["headers"])
    assert reactivated.status_code == 200
    assert reactivated.json()["machine"]["status"] == "pending"
    assert reactivated.json()["machine_api_key"] != machine["key"]
    assert client.get("/agent/verify", headers=headers).status_code == 401
    assert (
        client.get(
            "/agent/verify",
            headers={"X-Machine-Key": reactivated.json()["machine_api_key"]},
        ).status_code
        == 200
    )


def test_agent_email_is_sent_once_per_incident_and_records_failures(
    client, user_factory, machine_factory, monkeypatch
):
    from app import notifications
    from app.core import config

    user = user_factory()
    machine = machine_factory(user, activate=True)
    headers = machine["headers"]
    hostname = machine["machine"]["hostname"]
    assert client.post(
        "/metrics",
        headers=headers,
        json={"service_name": "mailer", "hostname": hostname, "cpu": 99, "memory": 99},
    ).status_code == 200

    sent = []

    class FakeSMTP:
        def __init__(self, host, port, timeout=10):
            sent.append(("init", host, port, timeout))

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def starttls(self):
            sent.append("tls")

        def login(self, user_name, password):
            sent.append("login")

        def send_message(self, message):
            sent.append(("sent", message["To"]))

    monkeypatch.setattr(notifications.smtplib, "SMTP", FakeSMTP)
    monkeypatch.setattr(config, "SMTP_HOST", "smtp.test")
    monkeypatch.setattr(config, "SMTP_PORT", 2525)
    monkeypatch.setattr(config, "SMTP_USER", None)
    monkeypatch.setattr(config, "SMTP_PASSWORD", None)
    monkeypatch.setattr(config, "SMTP_FROM", "from@test.local")
    monkeypatch.setattr(config, "SMTP_USE_TLS", True)
    monkeypatch.setattr(config, "SMTP_TIMEOUT", 5)

    success = client.post(
        "/analysis/run",
        headers=headers,
        json={
            "service_name": "mailer",
            "hostname": hostname,
            "notification_target": "alerts@test.local",
        },
    )
    assert success.status_code == 200
    report_id = success.json()["report_id"]
    session = SessionLocal()
    try:
        report = session.query(AnalysisReport).filter(AnalysisReport.id == report_id).first()
        assert report.notification_sent == 1
        assert report.notification_error is None
    finally:
        session.close()
    assert any(item[0] == "sent" and item[1] == "alerts@test.local" for item in sent if isinstance(item, tuple) and len(item) == 2)

    repeated = client.post(
        "/analysis/run",
        headers=headers,
        json={
            "service_name": "mailer",
            "hostname": hostname,
            "notification_target": "alerts@test.local",
        },
    )
    assert repeated.json()["report_id"] == report_id
    assert repeated.json()["incident_id"] == success.json()["incident_id"]
    assert len([item for item in sent if item[0] == "sent"]) == 1

    class BrokenSMTP(FakeSMTP):
        def send_message(self, message):
            raise RuntimeError("smtp down")

    def report_after_new_incident(service_name):
        body = {"service_name": service_name, "hostname": hostname}
        assert client.post("/metrics", headers=headers, json={**body, "cpu": 99, "memory": 99}).status_code == 200
        response = client.post(
            "/analysis/run", headers=headers, json={**body, "notification_target": "alerts@test.local"}
        )
        assert response.status_code == 200
        session = SessionLocal()
        try:
            return session.get(AnalysisReport, response.json()["report_id"])
        finally:
            session.close()

    monkeypatch.setattr(notifications.smtplib, "SMTP", BrokenSMTP)
    failed = report_after_new_incident("mailer-broken")
    assert failed.notification_sent == 0
    assert "smtp down" in (failed.notification_error or "")

    monkeypatch.setattr(config, "SMTP_HOST", None)
    unconfigured = report_after_new_incident("mailer-unconfigured")
    assert unconfigured.notification_sent == 0
    assert unconfigured.notification_error == "SMTP is not configured"
