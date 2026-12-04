# Monorepo build: uv needs the whole workspace present to resolve inter-package deps, even to
# run just this one service. Simplest-correct for now; revisit per-service build caching only if
# image build time actually becomes a problem (Phase 00 risk table: don't over-engineer tooling).
FROM python:3.11-slim

RUN pip install --no-cache-dir uv

WORKDIR /app
COPY pyproject.toml uv.lock ./
COPY packages ./packages
COPY services ./services

RUN uv sync --frozen --package stocksense_stream_engine

EXPOSE 8001
# Inside a container the port must be reachable from outside it.
ENV BIND_HOST=0.0.0.0
CMD ["uv", "run", "--package", "stocksense_stream_engine", "python", "-m", "stocksense_stream_engine.main"]
