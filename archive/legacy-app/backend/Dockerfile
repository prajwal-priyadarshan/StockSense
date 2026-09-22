FROM python:3.12-slim AS base

# psycopg2 (Postgres driver) needs libpq at runtime; build-essential + libpq-dev
# are only needed to compile it during `pip install`.
RUN apt-get update \
    && apt-get install -y --no-install-recommends build-essential libpq-dev curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Data directory for the default SQLite database (mount a volume here to persist it).
RUN mkdir -p /app/data

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD curl -f http://localhost:8000/health || exit 1

# Run pending migrations, then start the API. DATABASE_URL (see
# docker-compose.yml) points this at the postgres service; main.py only
# auto-creates tables for the sqlite fallback, so Postgres schema changes
# need this to land before uvicorn starts serving.
CMD ["sh", "-c", "alembic upgrade head && uvicorn main:app --host 0.0.0.0 --port 8000"]
