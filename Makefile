# Enterprise Multi-Agent System — developer task runner
# Usage: make <target>

IMAGE ?= enterprise-multi-agent
TAG   ?= local
PORT  ?= 8080

.PHONY: help install dev lint fmt type test test-cov run docker-build docker-run smoke clean

help:  ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-14s\033[0m %s\n", $$1, $$2}'

install:  ## Install runtime + provider deps
	pip install -e ".[all]"

dev:  ## Install everything including dev tooling
	pip install -e ".[all,dev]"

lint:  ## Lint with ruff
	ruff check enterprise_multi_agent tests

fmt:  ## Auto-format with ruff
	ruff check --fix enterprise_multi_agent tests
	ruff format enterprise_multi_agent tests

type:  ## Static type-check with mypy
	mypy enterprise_multi_agent

test:  ## Run the test suite (offline; uses mock provider)
	EMA_LLM_PROVIDER=mock pytest

test-cov:  ## Run tests with coverage report
	EMA_LLM_PROVIDER=mock pytest --cov=enterprise_multi_agent --cov-report=term-missing

run:  ## Run the API locally with hot reload
	uvicorn enterprise_multi_agent.api.app:app --reload --host 0.0.0.0 --port $(PORT)

docker-build:  ## Build the production container
	docker build -f deployment/Dockerfile -t $(IMAGE):$(TAG) .

docker-run:  ## Run the production container
	docker run --rm -p $(PORT):8080 --env-file .env $(IMAGE):$(TAG)

smoke:  ## Hit the health endpoint of a running instance
	curl -fsS http://localhost:$(PORT)/health | python -m json.tool

clean:  ## Remove caches and build artifacts
	rm -rf .pytest_cache .mypy_cache .ruff_cache .coverage htmlcov build dist *.egg-info
