# Run every target from the repository root.
SHELL := /bin/bash
export UV_CACHE_DIR := $(CURDIR)/.uv-cache

.DEFAULT_GOAL := help
.PHONY: help setup lint format test fetch-static load load-sample sample collector-start \
	collector-stop collector-status collector-logs collector-nohup-start collector-nohup-stop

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

fetch-static: ## Download the current schedule if it changed
	uv run python -m hfx_transit fetch-static

load: ## Load all collected data into data/warehouse.duckdb (rerun any time)
	uv run python -m hfx_transit load

load-sample: ## Load the committed sample into data/sample.duckdb
	HFX_DATA_DIR=data/sample HFX_DB_PATH=data/sample.duckdb uv run python -m hfx_transit load

sample: ## Rebuild data/sample from collected data (ARGS="--start 2026-12-16T06:00 --end ...")
	uv run python -m hfx_transit sample $(ARGS)

collector-start: ## Start the collector with launchd
	@ops/collector_ctl.sh start

collector-stop: ## Stop the launchd collector and save its data
	@ops/collector_ctl.sh stop

collector-status: ## Show whether data is arriving, and any gaps
	@ops/collector_ctl.sh status || true

collector-logs: ## Follow the collector log (Ctrl+C to leave)
	@ops/collector_ctl.sh logs

collector-nohup-start: ## Fallback: start the collector without launchd
	@ops/collector_ctl.sh nohup-start

collector-nohup-stop: ## Stop the fallback collector
	@ops/collector_ctl.sh nohup-stop
