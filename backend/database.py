from __future__ import annotations

import os
from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

from config import settings

DATABASE_URL = settings.DATABASE_URL or settings.SQLITE_URL

# On Vercel (and most serverless platforms) only /tmp is writable, and it isn't
# guaranteed to persist between invocations. Without an external DATABASE_URL
# (e.g. Supabase Postgres) a relative sqlite path would try to write next to
# the read-only deployment bundle and crash with "unable to open database
# file". Redirect to /tmp instead so the app at least boots; set DATABASE_URL
# for real persistence.
if os.environ.get("VERCEL") and DATABASE_URL.startswith("sqlite") and not settings.DATABASE_URL:
    DATABASE_URL = "sqlite:////tmp/stocknow.db"

ENGINE_KWARGS = {"connect_args": {"check_same_thread": False}} if DATABASE_URL.startswith("sqlite") else {}

engine = create_engine(DATABASE_URL, **ENGINE_KWARGS)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db() -> Generator:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
