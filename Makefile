PY      := uv run
COMPOSE ?= $(shell docker compose version >/dev/null 2>&1 && echo 'docker compose' || echo docker-compose)
COMPOSE_TEST := $(COMPOSE) -f docker-compose.yml -f docker-compose.test.yml

.PHONY: install test test-unit test-api test-frontend test-integration test-e2e bench lint \
        build up up-test up-bench down logs screenshots k6 eval

install:
	uv sync
	cd frontend && npm install

test: test-unit test-api test-frontend

test-unit:
	$(PY) pytest -m unit

test-api:
	$(PY) pytest -m api

test-frontend:
	cd frontend && npm test

test-integration:
	$(PY) pytest -m integration -p no:cacheprovider

test-e2e:
	$(PY) pytest -m e2e -k "not screenshots"

lint:
	$(PY) ruff check driftguard services tests bench
	$(PY) mypy driftguard services

coverage:
	$(PY) pytest -m "unit or api" --cov --cov-report=term-missing

build:
	$(COMPOSE) --profile build build

up: build
	$(COMPOSE) up -d --wait

up-test:
	$(COMPOSE_TEST) --profile build build
	$(COMPOSE_TEST) up -d --wait

up-bench: build
	$(COMPOSE) --profile benchmark up -d --wait prometheus

down:
	$(COMPOSE) --profile benchmark --profile sim down -v

logs:
	$(COMPOSE) logs -f --tail=100

screenshots:
	$(PY) playwright install chromium
	$(PY) pytest -m e2e tests/e2e/test_screenshots.py

k6:
	k6 run --summary-export bench/results/k6_summary.json bench/hotswap_load.js | tee bench/results/k6_output.txt

eval:
	$(PY) python bench/eval_pipeline.py --runs 20 --live --out bench/results

bench:
	$(PY) pytest -m bench
