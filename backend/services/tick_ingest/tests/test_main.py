from fastapi.testclient import TestClient
from stocksense_observability import HealthCheck
from stocksense_tick_ingest.main import create_app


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
            raise RuntimeError("redis down")

        return {"redis": ok if self._ready else failing}


def test_healthz_always_ok() -> None:
    app = create_app(_FakeAppState())
    with TestClient(app) as client:
        response = client.get("/healthz")
        assert response.status_code == 200


def test_readyz_reports_healthy() -> None:
    app = create_app(_FakeAppState(ready=True))
    with TestClient(app) as client:
        response = client.get("/readyz")
        assert response.status_code == 200
        assert response.json()["healthy"] is True


def test_readyz_reports_unhealthy() -> None:
    app = create_app(_FakeAppState(ready=False))
    with TestClient(app) as client:
        response = client.get("/readyz")
        assert response.status_code == 503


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
    assert state.stopped is True
