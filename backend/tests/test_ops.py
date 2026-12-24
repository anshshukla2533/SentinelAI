from concurrent.futures import ThreadPoolExecutor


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


def test_many_agents_at_once_do_not_exhaust_the_database(client, user_factory, machine_factory, monkeypatch):
    from app.database import engine

    # Fail quickly instead of after the normal 30 seconds.
    monkeypatch.setattr(engine.pool, "_timeout", 3)
    agent = machine_factory(user_factory(), activate=True)

    def verify(_):
        return client.get("/agent/verify", headers=agent["headers"]).status_code

    with ThreadPoolExecutor(60) as pool:
        assert set(pool.map(verify, range(180))) == {200}
