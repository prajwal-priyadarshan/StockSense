.PHONY: setup lint typecheck test up down reset migrate login-roles topics record-session calibrate eod run stop status \
	fe-install fe-dev fe-lint fe-test fe-build check

COMPOSE_FILE = infra/compose/docker-compose.infra.yml
BACKEND = cd backend &&
FRONTEND = cd frontend &&

# ---- backend (Python uv workspace in backend/) ----
setup:
	$(BACKEND) uv sync --all-packages

lint:
	$(BACKEND) uv run ruff check .
	$(BACKEND) uv run ruff format --check .

typecheck:
	$(BACKEND) uv run mypy packages/*/src services/*/src services/scouts/price/src replay/src
	$(BACKEND) uv run mypy workflows/src
	$(BACKEND) uv run mypy --scripts-are-modules scripts/run_migrations scripts/create_topics scripts/wait_for_infra scripts/reset_dev scripts/record_session scripts/run_services scripts/export_api_docs scripts/run_evaluation scripts/demo_snapshot

test:
	$(BACKEND) uv run pytest

up:
	docker compose -f $(COMPOSE_FILE) --profile workflows up -d
	$(BACKEND) uv run scripts/wait_for_infra

down:
	docker compose -f $(COMPOSE_FILE) down

reset:
	$(BACKEND) uv run scripts/reset_dev

migrate:
	$(BACKEND) uv run scripts/run_migrations

login-roles:
	$(BACKEND) uv run scripts/create_login_roles

topics:
	$(BACKEND) uv run scripts/create_topics

record-session:
	$(BACKEND) uv run scripts/record_session

calibrate:
	$(BACKEND) uv run scripts/run_calibration

eod:
	$(BACKEND) uv run scripts/run_eod

run: up migrate topics
	$(BACKEND) uv run scripts/run_services start

stop:
	$(BACKEND) uv run scripts/run_services stop

status:
	$(BACKEND) uv run scripts/run_services status

# ---- frontend (React + Vite in frontend/) ----
fe-install:
	$(FRONTEND) npm ci

fe-dev:
	$(FRONTEND) npm run dev

fe-lint:
	$(FRONTEND) npm run lint

fe-test:
	$(FRONTEND) npm test --if-present

fe-build:
	$(FRONTEND) npm run build

# ---- everything CI runs ----
check: lint typecheck test fe-lint fe-test fe-build
