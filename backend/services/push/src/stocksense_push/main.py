"""Push gateway entrypoint (PHASE-02 §6.7): WebSocket endpoint with subscribe/unsubscribe/ping,
the `live:{symbol}` -> conflation -> WebSocket relay (`QuoteRelay`), `/healthz`, `/readyz`,
`/metrics`.
"""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Protocol

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse, Response
from stocksense_clock import LiveClock
from stocksense_config import Settings
from stocksense_data_access import RedisClient
from stocksense_events import EventProducer
from stocksense_observability import (
    HealthCheck,
    configure_logging,
    configure_tracing,
    gauge,
    render_latest,
    run_checks,
)
from stocksense_schemas import ViewSubscriptionsPayload

from stocksense_push.handlers import PushConnectionHandler
from stocksense_push.relay import AlertRelay, QuoteRelay
from stocksense_push.sessions import SessionRegistry

SERVICE_NAME = "push-gateway"
ws_connections = gauge("ws_connections", "Open WebSocket connections")


class _EventProducerViewPublisher:
    def __init__(self, producer: EventProducer) -> None:
        self._producer = producer

    async def publish_view(self, session_id: str, symbols: list[str]) -> None:
        await self._producer.publish(
            "view.subscriptions",
            ViewSubscriptionsPayload(session_id=session_id, symbols=symbols),
        )


class AppState:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings if settings is not None else Settings()
        self.clock = LiveClock()
        self.redis = RedisClient(self.settings.redis_url)
        self.producer = EventProducer(
            self.settings.kafka_bootstrap_servers, SERVICE_NAME, self.clock
        )
        self.registry = SessionRegistry()
        self.handler = PushConnectionHandler(
            self.registry, _EventProducerViewPublisher(self.producer), self.clock
        )
        self.relay = QuoteRelay(
            self.redis, self.registry, self.clock, self.settings.push_conflation_ms
        )
        self.alert_relay = AlertRelay(self.redis, self.registry, self.clock)

    async def start(self) -> None:
        configure_logging(SERVICE_NAME, self.settings.stocksense_env.value)
        configure_tracing(SERVICE_NAME, self.settings.otel_exporter_otlp_traces_endpoint)
        await self.producer.start()
        await self.relay.start()
        await self.alert_relay.start()

    async def stop(self) -> None:
        await self.alert_relay.stop()
        await self.relay.stop()
        await self.producer.stop()
        await self.redis.close()

    async def readiness_checks(self) -> dict[str, HealthCheck]:
        return {"redis": self.redis.ping}


class AppStateProtocol(Protocol):
    registry: SessionRegistry
    handler: PushConnectionHandler

    async def start(self) -> None: ...
    async def stop(self) -> None: ...
    async def readiness_checks(self) -> dict[str, HealthCheck]: ...


def create_app(app_state: AppStateProtocol) -> FastAPI:
    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        await app_state.start()
        try:
            yield
        finally:
            await app_state.stop()

    app = FastAPI(title="StockSense Push Gateway", lifespan=lifespan)

    @app.get("/healthz")
    async def healthz() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/readyz")
    async def readyz() -> Response:
        status = await run_checks(await app_state.readiness_checks())
        return JSONResponse(
            {"healthy": status.healthy, "checks": status.checks},
            status_code=200 if status.healthy else 503,
        )

    @app.get("/metrics")
    async def metrics() -> Response:
        body, content_type = render_latest()
        return Response(content=body, media_type=content_type)

    @app.websocket("/ws")
    async def websocket_endpoint(websocket: WebSocket) -> None:
        await websocket.accept()
        ws_connections.inc()
        session_id = str(uuid.uuid4())
        session = app_state.registry.create(session_id)
        session.sender = websocket
        try:
            while True:
                raw = await websocket.receive_json()
                await app_state.handler.handle_message(session, raw)
        except WebSocketDisconnect:
            pass
        finally:
            ws_connections.dec()
            app_state.registry.remove(session_id)

    return app


def main() -> None:
    import uvicorn

    app = create_app(AppState())
    uvicorn.run(app, host="0.0.0.0", port=8003)  # noqa: S104 - dev/container bind-all is intended


if __name__ == "__main__":
    main()
