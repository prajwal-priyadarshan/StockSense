import logging
import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from auth import auth_configured, describe_auth
from config import settings
from database import DATABASE_URL, Base, SessionLocal, engine
from data.ticker_registry import seed_ticker_aliases
from routers.api import api_router
from pipeline.scheduler import start_scheduler
from pipeline.seed import seed_stocks

# Vercel (and most other serverless platforms) run each request in a short-lived,
# possibly-fresh process. An in-process APScheduler background thread never
# reliably fires there, so skip it and drive scoring via the /api/v1/pipeline/run
# endpoint + Vercel Cron (see vercel.json) instead.
IS_SERVERLESS = bool(os.environ.get("VERCEL"))

logger = logging.getLogger(__name__)

app = FastAPI(title="AI Stock Nowcasting System", version="0.1.0")

if settings.BACKEND_CORS_ORIGINS:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[str(origin) for origin in settings.BACKEND_CORS_ORIGINS],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )


@app.on_event("startup")
def on_startup() -> None:
    # SQLite (local dev, and the Vercel /tmp fallback) has no migration
    # runner in front of it, so keep auto-creating tables there. Postgres
    # (Docker/Render) is expected to already be at `alembic upgrade head` -
    # see backend/alembic/README.md - so schema changes go through a
    # migration instead of create_all() silently skipping ALTERs.
    if DATABASE_URL.startswith("sqlite"):
        Base.metadata.create_all(bind=engine)

    db = SessionLocal()
    try:
        seed_stocks(db)
        seed_ticker_aliases(db)
    finally:
        db.close()

    if not IS_SERVERLESS:
        start_scheduler()

    logger.warning("Supabase Auth: %s", describe_auth())
    if not auth_configured() and not settings.AUTH_REQUIRED:
        logger.warning(
            "Anyone can call /stocks/analyze and POST /pipeline/run and burn your "
            "Groq/market-data quota. Set SUPABASE_URL to enable auth, and "
            "AUTH_REQUIRED=true so a missing config fails instead of falling open."
        )


app.include_router(api_router, prefix=f"{settings.API_V1_STR}")


@app.get("/", include_in_schema=False)
def root() -> dict[str, str]:
    return {"status": "ok", "docs": "/docs"}


@app.get("/health", include_in_schema=False)
def health() -> dict[str, str]:
    return {"status": "healthy"}
