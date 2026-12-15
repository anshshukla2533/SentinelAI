def _seed_user_data(client, user, machine):
    hostname = machine["machine"]["hostname"]
    headers = machine["headers"]
    assert client.post(
        "/metrics",
        headers=headers,
        json={"service_name": "svc", "hostname": hostname, "cpu": 95, "memory": 95},
    ).status_code == 200
    assert client.post(
        "/logs",
        headers=headers,
        json={"service_name": "svc", "hostname": hostname, "level": "error", "message": "boom"},
    ).status_code == 200
    health = client.post(
        "/services/health",
        headers=headers,
        json={
            "service_name": "svc",
            "hostname": hostname,
            "running": False,
            "process_cpu": None,
            "process_memory": None,
        },
    )
    assert health.status_code == 200, health.text
    incident_id = health.json()["incident_id"]
    analysis = client.post(
        "/analysis/run",
        headers=headers,
        json={"service_name": "svc", "hostname": hostname, "window_minutes": 30},
    )
    assert analysis.status_code == 200, analysis.text
    return {"incident_id": incident_id, "report_id": analysis.json()["report_id"]}


def test_users_cannot_access_other_users_data(client, user_factory, machine_factory):
    user_a = user_factory()
    user_b = user_factory()
    machine_a = machine_factory(user_a, activate=True)
    machine_b = machine_factory(user_b, activate=True)
    data_a = _seed_user_data(client, user_a, machine_a)
    data_b = _seed_user_data(client, user_b, machine_b)

    machine_a_id = machine_a["machine"]["id"]
    machine_b_id = machine_b["machine"]["id"]

    machines_a = client.get("/machines", headers=user_a["headers"]).json()
    assert {item["id"] for item in machines_a} == {machine_a_id}

    services_a = client.get("/services", headers=user_a["headers"]).json()
    assert len(services_a) == 1
    assert services_a[0]["machine_id"] == machine_a_id

    metrics_a = client.get("/metrics?limit=500", headers=user_a["headers"]).json()
    assert metrics_a and all(item["machine_id"] == machine_a_id for item in metrics_a)

    logs_a = client.get("/logs?limit=500", headers=user_a["headers"]).json()
    assert logs_a and all(item["machine_id"] == machine_a_id for item in logs_a)

    incidents_a = client.get("/incidents?limit=500", headers=user_a["headers"]).json()
    incident_ids_a = {item["id"] for item in incidents_a}
    assert data_a["incident_id"] in incident_ids_a
    assert data_b["incident_id"] not in incident_ids_a
    assert all(item["machine_id"] == machine_a_id for item in incidents_a)

    reports_a = client.get("/reports?limit=500", headers=user_a["headers"]).json()
    report_ids_a = {item["id"] for item in reports_a}
    assert data_a["report_id"] in report_ids_a
    assert data_b["report_id"] not in report_ids_a
    assert all(item["machine_id"] == machine_a_id for item in reports_a)

    forbidden_calls = [
        ("post", f"/machines/{machine_b_id}/rotate-key", None),
        ("delete", f"/machines/{machine_b_id}", None),
        ("post", f"/machines/{machine_b_id}/reactivate", None),
        ("get", f"/metrics?machine_id={machine_b_id}", None),
        ("get", f"/logs?machine_id={machine_b_id}", None),
        ("get", f"/incidents?machine_id={machine_b_id}", None),
        ("get", f"/reports?machine_id={machine_b_id}", None),
        ("get", f"/incidents/{data_b['incident_id']}", None),
        ("patch", f"/incidents/{data_b['incident_id']}/status", {"status": "resolved"}),
        ("get", f"/incidents/{data_b['incident_id']}/context", None),
        ("get", f"/reports/{data_b['report_id']}", None),
        ("post", f"/reports/{data_b['report_id']}/notification/sent", None),
    ]
    for method, path, payload in forbidden_calls:
        kwargs = {"headers": user_a["headers"]}
        if payload is not None:
            kwargs["json"] = payload
        response = getattr(client, method)(path, **kwargs)
        assert response.status_code == 404, (method, path, response.status_code, response.text)

    # A machine key writes into A's owner and organization, not B's.
    assert client.post(
        "/metrics",
        headers=machine_a["headers"],
        json={"service_name": "only-a", "hostname": machine_a["machine"]["hostname"], "cpu": 5, "memory": 5},
    ).status_code == 200
    metrics_b = client.get("/metrics?limit=500", headers=user_b["headers"]).json()
    assert all(item["service_name"] != "only-a" for item in metrics_b)
