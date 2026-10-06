.PHONY: setup lint typecheck test up down reset migrate topics record-session calibrate eod run stop status

COMPOSE_FILE = infra/compose/docker-compose.infra.yml

setup:
	uv sync --all-packages

lint:
	uv run ruff check .
	uv run ruff format --check .

typecheck:
	uv run mypy packages/*/src services/*/src services/scouts/price/src replay/src
	uv run mypy workflows/src
	uv run mypy --scripts-are-modules infra/scripts/run_migrations infra/scripts/create_topics infra/scripts/wait_for_infra infra/scripts/reset_dev infra/scripts/record_session infra/scripts/run_services

test:
	uv run pytest

up:
	docker compose -f $(COMPOSE_FILE) up -d
	uv run infra/scripts/wait_for_infra

down:
	docker compose -f $(COMPOSE_FILE) down

reset:
	uv run infra/scripts/reset_dev

migrate:
	uv run infra/scripts/run_migrations

topics:
	uv run infra/scripts/create_topics

record-session:
	uv run infra/scripts/record_session

calibrate:
	uv run infra/scripts/run_calibration

eod:
	uv run infra/scripts/run_eod

run: up migrate topics
	uv run infra/scripts/run_services start

stop:
	uv run infra/scripts/run_services stop

status:
	uv run infra/scripts/run_services status
