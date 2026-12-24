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

# Streamlit reads .streamlit/config.toml in the repository root. Its home folder files go to .cache.
STREAMLIT := HOME=$(CURDIR)/.cache/streamlit-home dashboard/.venv/bin/streamlit

.DEFAULT_GOAL := help
.PHONY: help setup lint format test check-dashes fetch-static weather load load-sample sample models models-sample \
	build build-sample docs notebook notebook-sample report limits-report refresh exports exports-sample \
	dashboard dashboard-test dashboard-requirements collector-start \
	collector-stop collector-status collector-logs collector-nohup-start collector-nohup-stop

help: ## List the available targets
	@grep -hE '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F ':.*## ' '{printf "  %-20s %s\n", $$1, $$2}'

setup: ## Create both environments and install locked dependencies
	uv sync
	uv sync --project dbt
	uv sync --project notebooks
	uv sync --project dashboard

lint: ## Check code style
	uv run ruff check .
	uv run ruff format --check .

format: ## Fix code style
	uv run ruff check --fix .
	uv run ruff format .

test: ## Run the tests
	uv run pytest

check-dashes: ## Fail on any em dash outside the official licence name
	@ops/check_em_dashes.sh

fetch-static: ## Download the current schedule if it changed
	uv run python -m hfx_transit fetch-static

weather: ## Download daily weather for Halifax Stanfield airport from Environment Canada
	uv run python -m hfx_transit fetch-weather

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

exports: ## Write the marts in data/warehouse.duckdb to exports/latest/*.csv (for Power BI and the dashboard)
	uv run python -m hfx_transit export --out exports/latest

exports-sample: ## Write the marts in data/sample.duckdb to exports/sample/*.csv
	HFX_DB_PATH=$(SAMPLE_DB) uv run python -m hfx_transit export --out exports/sample

dashboard: ## Open the dashboard at http://localhost:8501 (reads exports/, stop with Ctrl+C)
	@mkdir -p $(CURDIR)/.cache/streamlit-home
	$(STREAMLIT) run dashboard/app.py --server.address localhost

dashboard-test: ## Run every dashboard page on both datasets and check for errors
	@mkdir -p $(CURDIR)/.cache/streamlit-home
	HOME=$(CURDIR)/.cache/streamlit-home dashboard/.venv/bin/python -m pytest -c dashboard/pyproject.toml dashboard/tests

dashboard-requirements: ## Write dashboard/requirements.txt for Streamlit Community Cloud
	uv export --project dashboard --no-dev --no-hashes --no-header --frozen \
		--output-file dashboard/requirements.txt

report: ## Write the findings, status and usable hours into README.md and docs/memo.md
	uv run python -m hfx_transit report

limits-report: ## Show how many routes, stops and segments the limits in dbt_project.yml rank
	uv run python -m hfx_transit limits-report

refresh: weather build exports notebook report ## After new data: weather, rebuild, export, rerun the notebook, rewrite the docs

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
