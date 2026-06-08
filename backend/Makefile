.DEFAULT_GOAL := help
VENV := .venv
PY := $(VENV)/bin/python
PIP := $(VENV)/bin/pip

.PHONY: help setup seed run lint type test eval check docker clean

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | \
		awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-10s\033[0m %s\n", $$1, $$2}'

setup: ## Create venv and install backend (with dev extras)
	python3 -m venv $(VENV)
	$(PIP) install --upgrade pip
	$(PIP) install -e ".[dev]"

seed: ## Generate the sample ecommerce SQLite database
	$(PY) -m app.db.seed

run: ## Run the API (auto-reload)
	$(VENV)/bin/uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

lint: ## Lint + format check
	$(VENV)/bin/ruff check app tests evals
	$(VENV)/bin/ruff format --check app tests evals

format: ## Auto-format
	$(VENV)/bin/ruff check --fix app tests evals
	$(VENV)/bin/ruff format app tests evals

type: ## Type-check (mypy strict)
	$(VENV)/bin/mypy app evals

test: ## Run tests (offline, with fakes)
	$(VENV)/bin/pytest

eval: ## Run the RAG eval harness (offline). Pass ARGS=--live for the real model.
	$(PY) -m evals.run_evals $(ARGS)

check: lint type test ## Lint + type + test (CI gate)

docker: ## Build the backend docker image
	docker build -t rag-ai-backend .

clean: ## Remove generated data and caches
	rm -rf data/chroma data/ecommerce.db .pytest_cache .mypy_cache .ruff_cache htmlcov .coverage
	find . -type d -name __pycache__ -prune -exec rm -rf {} +
