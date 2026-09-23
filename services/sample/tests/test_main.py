from fastapi.testclient import TestClient
from stocksense_observability import HealthCheck
from stocksense_sample.main import create_app


class _FakeAppState:
    def __init__(self, *, ready: bool = True) -> None:
        self.started = False
        self.stopped = False
        self._ready = ready

    async def start(self) -> None:
        self.started = True

    async def stop(self) -> None:
        self.stopped = True

    async def readiness_checks(self) -> dict[str, HealthCheck]:
        async def ok() -> None:
            return None

        async def failing() -> None:
            raise RuntimeError("db down")

        return {"postgres": ok if self._ready else failing}


def test_healthz_always_ok() -> None:
    app = create_app(_FakeAppState())
    with TestClient(app) as client:
        response = client.get("/healthz")
        assert response.status_code == 200
        assert response.json() == {"status": "ok"}


def test_readyz_reports_healthy_when_checks_pass() -> None:
    app = create_app(_FakeAppState(ready=True))
    with TestClient(app) as client:
        response = client.get("/readyz")
        assert response.status_code == 200
        body = response.json()
        assert body["healthy"] is True
        assert body["checks"]["postgres"] == "ok"


def test_readyz_reports_503_when_a_check_fails() -> None:
    app = create_app(_FakeAppState(ready=False))
    with TestClient(app) as client:
        response = client.get("/readyz")
        assert response.status_code == 503
        body = response.json()
        assert body["healthy"] is False
        assert "db down" in body["checks"]["postgres"]


def test_metrics_exposes_prometheus_text_format() -> None:
    app = create_app(_FakeAppState())
    with TestClient(app) as client:
        response = client.get("/metrics")
        assert response.status_code == 200
        assert "text/plain" in response.headers["content-type"]


def test_lifespan_starts_and_stops_app_state() -> None:
    state = _FakeAppState()
    app = create_app(state)
    with TestClient(app):
        assert state.started is True
        assert state.stopped is False
    assert state.stopped is True
