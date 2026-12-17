PY      := uv run
COMPOSE ?= $(shell docker compose version >/dev/null 2>&1 && echo 'docker compose' || echo docker-compose)
COMPOSE_TEST := $(COMPOSE) -f docker-compose.yml -f docker-compose.test.yml

.PHONY: install test test-unit test-api test-frontend test-integration test-e2e bench lint \
        build up up-test up-bench down logs screenshots k6 eval reset e2e-image noisy publish capacity bench-cloud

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

E2E_RUN := docker run --rm --network host --user $(shell id -u):$(shell id -g) -e HOME=/tmp -v $(CURDIR):/work -w /work -e DRIFTGUARD_E2E_RESET=0 driftguard-e2e:latest

e2e-image:
	docker build -f docker/e2e.Dockerfile -t driftguard-e2e:latest .

reset:  ## fresh Redis + re-seeded Champion v1, hot path restarted
	$(COMPOSE) exec -T redis redis-cli FLUSHALL
	$(COMPOSE) run --rm init python -m services.bootstrap.seed --force
	$(COMPOSE) restart serving-api monitor
	@until curl -sf localhost:8000/health/status >/dev/null; do sleep 1; done

test-e2e: e2e-image reset
	$(E2E_RUN) pytest -m e2e tests/e2e/test_dashboard.py -p no:cacheprovider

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

screenshots: e2e-image reset
	$(E2E_RUN) pytest -m e2e tests/e2e/test_screenshots.py -p no:cacheprovider

k6:
	k6 run --summary-export bench/results/k6_summary.json bench/hotswap_load.js | tee bench/results/k6_output.txt

eval:
	$(PY) python bench/eval_pipeline.py --live --live-runs 10 --out bench/results  # 100-seed stats + 10 live runs

capacity:  ## throughput steps on one worker (run against `make up`)
	k6 run --summary-export bench/results/capacity_summary.json bench/capacity.js | tee bench/results/capacity_output.txt

bench-cloud:  ## live AWS stack: cold start, warm latency, 5 recovery runs (needs deploy/.env.deploy)
	$(PY) python bench/cloud_bench.py --runs 5 --cold 3 --out bench/results

noisy:
	$(PY) python bench/noisy_neighbor.py --api http://localhost:8000

publish:  ## copy benchmark numbers into the landing page + README summary
	$(PY) python bench/publish_results.py

bench:
	$(PY) pytest -m bench
