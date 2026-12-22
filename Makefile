# Run every target from the repository root.
SHELL := /bin/bash
export UV_CACHE_DIR := $(CURDIR)/.uv-cache

# dbt has its own environment in dbt/.venv, so it can never change packages that the running
# collector uses.
WAREHOUSE := $(CURDIR)/data/warehouse.duckdb
SAMPLE_DB := $(CURDIR)/data/sample.duckdb
DBT := DBT_PROFILES_DIR=$(CURDIR)/dbt dbt/.venv/bin/dbt

# Jupyter and matplotlib keep their settings and caches here, not in the home folder.
JUPYTER := JUPYTER_CONFIG_DIR=$(CURDIR)/.cache/jupyter/config \
	JUPYTER_DATA_DIR=$(CURDIR)/.cache/jupyter/data JUPYTER_RUNTIME_DIR=$(CURDIR)/.cache/jupyter/runtime \
	IPYTHONDIR=$(CURDIR)/.cache/ipython MPLCONFIGDIR=$(CURDIR)/.cache/matplotlib \
	JUPYTER_PLATFORM_DIRS=1 notebooks/.venv/bin/jupyter

.DEFAULT_GOAL := help
.PHONY: help setup lint format test fetch-static load load-sample sample models models-sample \
	build build-sample docs notebook notebook-sample readme-coverage collector-start \
	collector-stop collector-status collector-logs collector-nohup-start collector-nohup-stop

help: ## List the available targets
	@grep -hE '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F ':.*## ' '{printf "  %-20s %s\n", $$1, $$2}'

setup: ## Create both environments and install locked dependencies
	uv sync
	uv sync --project dbt
	uv sync --project notebooks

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

models: ## Build and test the dbt models in data/warehouse.duckdb
	HFX_DB_PATH=$(WAREHOUSE) $(DBT) build --project-dir dbt

models-sample: ## Build and test the dbt models in data/sample.duckdb
	HFX_DB_PATH=$(SAMPLE_DB) $(DBT) build --project-dir dbt

build: load models ## Load new data, then build and test the models (rerun any time)

build-sample: load-sample models-sample ## The same, with the committed sample

docs: ## Write the model documentation to dbt/target/static_index.html
	HFX_DB_PATH=$(WAREHOUSE) $(DBT) docs generate --static --project-dir dbt

notebook: ## Run notebooks/analysis.ipynb on data/warehouse.duckdb and save its results
	HFX_DB_PATH=$(WAREHOUSE) $(JUPYTER) nbconvert --to notebook --execute --inplace \
		--ExecutePreprocessor.timeout=900 notebooks/analysis.ipynb

readme-coverage: ## Update the usable hours tables in README.md from data/warehouse.duckdb
	uv run python -m hfx_transit coverage-report

notebook-sample: ## Check that the notebook runs on the sample (writes to .cache, not the notebook)
	HFX_DB_PATH=$(SAMPLE_DB) $(JUPYTER) nbconvert --to notebook --execute \
		--ExecutePreprocessor.timeout=900 --output-dir $(CURDIR)/.cache notebooks/analysis.ipynb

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
