from datetime import UTC, datetime

from fastapi.testclient import TestClient
from stocksense_clock import ReplayClock
from stocksense_observability import HealthCheck
from stocksense_push.handlers import PushConnectionHandler
from stocksense_push.main import create_app
from stocksense_push.sessions import SessionRegistry


class _FakeViewPublisher:
    def __init__(self) -> None:
        self.calls: list[tuple[str, list[str]]] = []

    async def publish_view(self, session_id: str, symbols: list[str]) -> None:
        self.calls.append((session_id, symbols))


class _FakeAppState:
    def __init__(self, *, ready: bool = True) -> None:
        self.registry = SessionRegistry()
        self.publisher = _FakeViewPublisher()
        clock = ReplayClock(datetime(2026, 9, 23, 4, 0, tzinfo=UTC), holidays=frozenset())
        self.handler = PushConnectionHandler(self.registry, self.publisher, clock)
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
        assert client.get("/healthz").status_code == 200


def test_readyz_reports_healthy_and_unhealthy() -> None:
    app = create_app(_FakeAppState(ready=True))
    with TestClient(app) as client:
        assert client.get("/readyz").status_code == 200

    app = create_app(_FakeAppState(ready=False))
    with TestClient(app) as client:
        assert client.get("/readyz").status_code == 503


def test_metrics_exposes_prometheus_text_format() -> None:
    app = create_app(_FakeAppState())
    with TestClient(app) as client:
        response = client.get("/metrics")
        assert "text/plain" in response.headers["content-type"]


def test_websocket_connect_creates_and_removes_a_session() -> None:
    state = _FakeAppState()
    app = create_app(state)
    with TestClient(app) as client, client.websocket_connect("/ws"):
        assert len(state.registry._sessions) == 1  # noqa: SLF001

    assert len(state.registry._sessions) == 0  # noqa: SLF001


def test_lifespan_starts_and_stops_app_state() -> None:
    state = _FakeAppState()
    app = create_app(state)
    with TestClient(app):
        assert state.started is True
    assert state.stopped is True
