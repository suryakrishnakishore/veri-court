# VeriCourt Makefile. Do NOT run `pre-commit install` (I will).

.PHONY: help dev-infra migrate api web check check-api check-web check-integration secrets-scan openapi up down logs

help: ## Print this help message
	@grep -h -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-20s\033[0m %s\n", $$1, $$2}' | sort

dev-infra: ## Start Postgres and Redis in Docker
	docker compose up -d --wait postgres redis

migrate: ## Apply Alembic migrations as owner on the host (requires make dev-infra)
	cd apps/api && APP_ENV=dev \
		MIGRATION_DATABASE_URL=postgresql+asyncpg://vericourt:vericourt_dev_only@localhost:5433/vericourt \
		uv run alembic upgrade head

api: ## Run backend on :8000 with reload on the host (requires make dev-infra)
	cd apps/api && APP_ENV=dev uv run uvicorn vericourt.main:app --reload --host 127.0.0.1 --port 8000

web: ## Run frontend on :5173
	pnpm -C apps/web dev

check: check-api check-web ## Lint, types and tests (no Docker needed)
check-api: ## ruff check, ruff format --check, mypy, pytest-unit
	cd apps/api && uv run ruff check .
	cd apps/api && uv run ruff format --check .
	cd apps/api && uv run mypy src
	cd apps/api && uv run pytest -m "not integration"

check-web: ## lint, typecheck, test
	pnpm -C apps/web run lint
	pnpm -C apps/web run typecheck
	pnpm -C apps/web run test

check-integration: migrate ## Real Postgres + Redis integration tests
	cd apps/api && APP_ENV=test \
		DATABASE_URL=postgresql+asyncpg://vericourt_app:vericourt_dev_only@localhost:5433/vericourt \
		MIGRATION_DATABASE_URL=postgresql+asyncpg://vericourt:vericourt_dev_only@localhost:5433/vericourt \
		REDIS_URL=redis://localhost:6380/0 \
		uv run pytest -m integration

secrets-scan: ## Run gitleaks over the working tree
	docker run --rm \
		-v "$$(pwd):/repo:ro" \
		-w /repo \
		--user "$$(id -u):$$(id -g)" \
		zricethezav/gitleaks:v8.24.2 \
		dir --config /repo/.gitleaks.toml --redact --no-banner --no-color --verbose /repo

openapi: ## Export OpenAPI spec and regenerate TS schema
	cd apps/api && uv run python scripts/export_openapi.py
	pnpm -C apps/web run gen:api

up: ## Full stack in Docker
	docker compose up -d --build --wait

down: ## Stop containers (keeps data)
	docker compose down

logs: ## Show service logs
	docker compose logs -f
