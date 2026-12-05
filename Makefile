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
        coverage lint format secret-scan audit sast check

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

check: lint sast secret-scan audit coverage ## Everything CI runs
