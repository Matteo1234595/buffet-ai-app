# Forge OS — developer commands. Run from the repository root.
# Secrets come from the environment / a local .env (never committed).
SHELL := /bin/bash
BACKEND := backend
VENV := $(BACKEND)/.venv
PY := $(VENV)/bin/python
BIN := $(VENV)/bin

-include .env
export

.PHONY: help venv install db-up db-down db-bootstrap migrate dev token test isolation \
        coverage lint format secret-scan audit sast check web-install web-dev web-build e2e

help:
	@grep -E '^[a-z-]+:.*?## ' $(MAKEFILE_LIST) | awk -F':.*?## ' '{printf "  %-14s %s\n", $$1, $$2}'

venv: ## Create the virtualenv
	python3 -m venv $(VENV)

install: venv ## Install pinned runtime + dev dependencies
	$(BIN)/pip install -e "$(BACKEND)[dev]"

db-up: ## Start local Postgres (docker compose)
	docker compose up -d --wait postgres

db-down: ## Stop local Postgres
	docker compose down

DB ?= forge_dev
db-bootstrap: ## Create roles and database DB=forge_dev (needs FORGE_ADMIN_DATABASE_URL, *_PASSWORD)
	$(PY) -m forge.devtools.db_bootstrap $(DB)

migrate: ## Apply migrations as forge_owner (needs FORGE_MIGRATIONS_DATABASE_URL)
	cd $(BACKEND) && .venv/bin/alembic upgrade head

dev: ## Run the API locally with reload
	cd $(BACKEND) && .venv/bin/uvicorn --factory forge.api.app:main --reload --host 127.0.0.1 --port 8000

worker: ## Run the job worker (document extraction); needs FORGE_WORKER_DATABASE_URL, FORGE_DOCUMENT_STORAGE_DIR
	cd $(BACKEND) && .venv/bin/python -m forge.worker

token: ## Issue a dev JWT: make token SUBJECT=FORGE-TEST-alice [MFA=1]
	$(PY) -m forge.devtools.dev_token --subject $(SUBJECT) $(if $(MFA),--mfa,)

test: ## Full test suite (needs a reachable Postgres superuser)
	cd $(BACKEND) && .venv/bin/pytest

isolation: ## Tenant isolation tests only (blocking gate)
	cd $(BACKEND) && .venv/bin/pytest -m isolation

coverage: ## Tests with coverage gate (fail_under in pyproject)
	cd $(BACKEND) && .venv/bin/coverage run -m pytest && .venv/bin/coverage report

lint: ## ruff + format check + mypy strict + import-linter
	cd $(BACKEND) && .venv/bin/ruff check . && .venv/bin/ruff format --check . \
	  && .venv/bin/mypy && .venv/bin/lint-imports

format: ## Auto-format
	cd $(BACKEND) && .venv/bin/ruff format . && .venv/bin/ruff check --fix .

secret-scan: ## Scan tracked files for secrets
	$(PY) scripts/secret_scan.py

audit: ## Dependency vulnerability audit
	$(BIN)/pip-audit --skip-editable

sast: ## Static security analysis
	cd $(BACKEND) && .venv/bin/bandit -q -c pyproject.toml -r src

web-install: ## Install pinned frontend dependencies (lockfile, no install scripts)
	cd frontend && npm ci --ignore-scripts

web-dev: ## Run the frontend on 127.0.0.1:3000 with the local dev login
	cd frontend && NEXT_PUBLIC_FORGE_AUTH_MODE=dev npm run dev

web-build: ## Type check + production build of the frontend
	cd frontend && npm run typecheck && NEXT_PUBLIC_FORGE_AUTH_MODE=oidc npm run build

e2e: ## Playwright E2E against the running local stack (make dev + make web-dev)
	cd frontend && npm run e2e

check: lint sast secret-scan audit coverage web-build ## Everything CI runs
