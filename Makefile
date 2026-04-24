# ─────────────────────────────────────────────────────────────────────────────
#  Makefile – Smart Document Analyzer developer convenience targets
# ─────────────────────────────────────────────────────────────────────────────
.PHONY: setup run docker-build docker-up docker-down test lint clean help

PYTHON   := python3.11
VENV     := .venv
PIP      := $(VENV)/bin/pip
STREAMLIT := $(VENV)/bin/streamlit
PYTEST   := $(VENV)/bin/pytest

help:           ## Show this help message
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | \
	  awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-18s\033[0m %s\n", $$1, $$2}'

setup:          ## Create venv and install all dependencies
	$(PYTHON) -m venv $(VENV)
	$(PIP) install --upgrade pip
	$(PIP) install -r requirements.txt
	@[ -f .env ] || cp .env.template .env
	@echo "\n✅  Setup complete. Edit .env with your API keys, then run: make run"

run:            ## Launch Streamlit app
	$(STREAMLIT) run app.py --server.port 8501 --browser.gatherUsageStats false

docker-build:   ## Build Docker image
	docker compose build

docker-up:      ## Start all services with Docker Compose
	docker compose up -d

docker-down:    ## Stop all Docker services
	docker compose down

test:           ## Run test suite
	$(PYTEST) tests/ -v --tb=short

lint:           ## Run ruff linter
	$(VENV)/bin/ruff check src/ app.py config.py

clean:          ## Remove __pycache__, .pytest_cache, build artefacts
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name .pytest_cache -exec rm -rf {} + 2>/dev/null || true
	find . -name "*.pyc" -delete
	@echo "🧹 Clean complete."

clean-data:     ## ⚠ Delete all uploaded/processed data and the vector store
	@echo "WARNING: This will delete all indexed documents. Press Ctrl-C to abort."
	@sleep 3
	rm -rf data/uploads/* data/processed/* data/vectorstore/* logs/*
	@echo "🗑  Data cleared."
