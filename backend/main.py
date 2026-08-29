import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from config import settings
from database import Base, SessionLocal, engine
from routers.api import api_router
from pipeline.scheduler import start_scheduler
from pipeline.seed import seed_stocks

# Vercel (and most other serverless platforms) run each request in a short-lived,
# possibly-fresh process. An in-process APScheduler background thread never
# reliably fires there, so skip it and drive scoring via the /api/v1/pipeline/run
# endpoint + Vercel Cron (see vercel.json) instead.
IS_SERVERLESS = bool(os.environ.get("VERCEL"))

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
    Base.metadata.create_all(bind=engine)

    db = SessionLocal()
    try:
        seed_stocks(db)
    finally:
        db.close()

    if not IS_SERVERLESS:
        start_scheduler()


app.include_router(api_router, prefix=f"{settings.API_V1_STR}")


@app.get("/", include_in_schema=False)
def root() -> dict[str, str]:
    return {"status": "ok", "docs": "/docs"}


@app.get("/health", include_in_schema=False)
def health() -> dict[str, str]:
    return {"status": "healthy"}
