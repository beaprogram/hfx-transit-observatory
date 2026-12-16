# Run every target from the repository root.
SHELL := /bin/bash
export UV_CACHE_DIR := $(CURDIR)/.uv-cache

.DEFAULT_GOAL := help
.PHONY: help setup lint format test

help: ## List the available targets
	@grep -hE '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F ':.*## ' '{printf "  %-20s %s\n", $$1, $$2}'

setup: ## Create .venv and install locked dependencies
	uv sync

lint: ## Check code style
	uv run ruff check .
	uv run ruff format --check .

format: ## Fix code style
	uv run ruff check --fix .
	uv run ruff format .

test: ## Run the tests
	uv run pytest
