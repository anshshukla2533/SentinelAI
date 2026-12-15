def test_health_and_ready(client):
    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"
    assert health.headers.get("X-Request-ID")

    ready = client.get("/ready")
    assert ready.status_code == 200
    assert ready.json()["status"] == "ready"


def test_list_pagination_bounds(client, user_factory):
    user = user_factory()
    assert client.get("/incidents?limit=0", headers=user["headers"]).status_code == 422
    assert client.get("/logs?limit=501", headers=user["headers"]).status_code == 422
    assert client.get("/reports?offset=-1", headers=user["headers"]).status_code == 422


def test_ready_returns_503_when_database_is_down(monkeypatch):
    from fastapi import HTTPException

    from app import main as api

    class BrokenEngine:
        def connect(self):
            raise RuntimeError("database unavailable")

    monkeypatch.setattr(api, "engine", BrokenEngine())
    try:
        api.readiness_check()
        raise AssertionError("ready should return 503")
    except HTTPException as error:
        assert error.status_code == 503
        assert error.detail == "Database unavailable"
