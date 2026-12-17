# DriftGuard

[![CI/CD](https://github.com/nimishog/DriftGuard/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/nimishog/DriftGuard/actions/workflows/ci.yml) [![Live demo](https://img.shields.io/badge/demo-live-22d3ee)](https://driftguard-two.vercel.app)

**Models that heal themselves.** DriftGuard is an event-driven, dual-plane continuous-training system. A millisecond **hot serving path** stays completely separate from an **asynchronous control plane**. The control plane detects statistical drift, retrains in a sandboxed container, gates the challenger against the champion, and hot-swaps it in with zero downtime. The whole stack runs locally with one `docker compose up`, and the same code deploys to a near-$0 scale-to-zero cloud stack on Google Cloud Run or AWS Lambda.

**Live demo:** https://driftguard-two.vercel.app (dashboard at [/app](https://driftguard-two.vercel.app/app)). It runs on AWS Lambda, S3, Upstash Redis and GitHub Actions, and scales to zero, so the first request after idle takes ~10 s while Lambda cold-starts. The simulator and rollback require the admin key. Every push to `main` that passes all tests is deployed automatically (see [CD](docs/AWS_LAMBDA.md#continuous-deployment-test-gated)).

![Landing page](docs/screenshots/landing-hero-dark.png)

| Mission Control, mid-recovery | Champion vs Challenger registry |
|---|---|
| ![Mission Control](docs/screenshots/app-healed-dark.png) | ![Registry](docs/screenshots/app-registry-dark.png) |

## Results (measured on a laptop CPU)

| What | Result | How |
|---|---|---|
| End-to-end recovery (MTTR) | **3.11 s** mean · 3.26 s p95, from drift injection until the fixed model serves traffic | 10 live runs, `make eval` |
| Accuracy under concept drift | **47% → 94.5%** (F1 0.61 → 0.95) after automatic retraining | offline sweep, 10 seeds |
| Zero-downtime hot-swap under load | **0 failed** of 36,002 requests at 400 RPS while v1 → v2 swapped mid-test (9,297 served by v1, 26,704 by v2) · p95 1.8 ms · p99 3.1 ms | k6, `make k6` |
| False-alarm rate | **2.4%** of clean 200-sample windows (family-wise α = 0.05) | 250 windows |
| Detection | 100% of shifts of 0.2σ, 0.5σ and 1.0σ caught in the first 200-sample window | 10 seeds per shift |
| Drift-test cost | **5.8 ms** per window (4 KS tests and 2 PSI tests) | |
| Noisy-neighbour isolation | p95 latency 13.7 ms idle vs 15.6 ms while the trainer runs | `make noisy` |

The full tables are in [`bench/results/results.md`](bench/results/results.md). MTTR breaks down as: detection 0.11 s, then waiting for labels + lock + Docker spawn 2.68 s, then retrain + validate 0.26 s, then hot-swap 0.06 s.

> **About the k6 runs.** The first run never swapped: its load used a different channel mix from training, and false alarms on that *unlabelled* traffic spawned trainers that couldn't train, using up the cooldown. That exposed a real design flaw. **Retraining now requires ground truth**: a drifted window without labels is parked (no lock, no container, no cooldown) until its delayed labels arrive. In the latest run, 141 alarms on unlabelled load traffic spawned zero trainers, and the real injection at t = 19.5 s was live as v2 at t = 22.7 s.

## Architecture

```
            HOT SERVING PATH (ms)                               Mission Control (React)
 client ──► FastAPI /predict ──► response + model_version        ▲  SSE /events/stream
                 │  in-RAM model, RLock pointer swap ─────────────┘
                 │ BackgroundTask XADD (non-blocking, circuit-breaker on Redis)
 ────────────────▼──────────── ASYNCHRONOUS CONTROL PLANE (s) ──────────────────────────
  Redis Streams ─► Drift Monitor ─► SET lock NX EX 600 ─► docker run trainer ─► Gate ─► Registry
  (features,       KS + PSI per       + cooldown            (DooD, 2 GB/2 CPU,   ΔF1≥.03  atomic
   labels, events)  200-sample window                         auto_remove)               os.replace
                                                                         │
                              POST /internal/reload ◄────────────────────┘  (+ baseline refresh)
```

| # | Component | Runtime | Role |
|---|---|---|---|
| 1 | Mission Control | React, Vite, Tailwind, Recharts, GSAP, Framer Motion (self-hosted DM Sans / IBM Plex Mono) | animated landing page plus a live dashboard: status, simulator, drift charts, registry with rollback, event log |
| 2 | Traffic & drift simulator | Python | normal or shifted traffic, then delayed ground-truth labels |
| 3 | Serving API | FastAPI + Uvicorn | in-memory inference, async telemetry, SSE, zero-downtime hot-swap and rollback |
| 4 | Redis | Redis 7 | `feature_stream`, `label_stream`, `pipeline_events`, retraining lock, live model pointer |
| 5 | Drift monitor | Python worker | consumer-group windows, KS/PSI tests, cooldown and lock, trainer spawned through `docker.sock` |
| 6 | Ephemeral trainer | short-lived container | joins labels, trains the challenger, gates it, promotes atomically, refreshes the baseline |
| 7 | Storage | `data_store` and `model_registry` volumes | feature store and versioned registry, mounted `:ro` and `:rw` as each service needs |
| 8 | Benchmark layer | Prometheus + k6 (`--profile benchmark`) | metrics scraping and load tests; uses no resources unless enabled |

Further reading:

- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md): design patterns, failure modes and statistics
- [`docs/CONTRACTS.md`](docs/CONTRACTS.md): endpoints, Redis keys and storage layout
- [`docs/CLOUD.md`](docs/CLOUD.md): Cloud Run, Upstash, R2 and GitHub Actions
- [`docs/AWS_LAMBDA.md`](docs/AWS_LAMBDA.md): AWS Lambda (Function URL with streaming), S3, Upstash and GitHub Actions

## Quickstart

```bash
make up                 # builds images (incl. driftguard-trainer) and starts the stack
open http://localhost:5173        # → "Mission Control" → Traffic simulator → Presets → "Severe drift"
```

Watch the state pill go **Healthy → Drift Detected → Retraining → Hot-Swapping → Healthy**. The badge flips to `v2`, and every transition appears in the live log. You can roll back to `v1` with one click.

## Does it actually fix the model?

Detecting drift needs no labels. **Fixing** concept drift, where P(y|x) changes, does. The simulator therefore uses a deterministic oracle: `f₁` before drift and `f₂` after it. It posts the true labels to `/feedback`, the trainer joins them onto the drifted window, and both models are scored on the same holdout. The stale champion falls to 47% accuracy on drifted data, and the promoted challenger recovers to 94%.

## Tests

```bash
make test               # unit + API (229 tests, ~30 s) and frontend (49 Vitest tests)
make up-test && make test-integration   # 10 tests on the real compose stack, real DooD trainer
make test-e2e           # Playwright (official image) drives the UI through a full self-healing run
make bench              # benchmark-harness contract tests
```

**CI/CD.** Every push runs ruff, mypy, the unit, API and frontend tests, a production build, the Docker integration suite and a Playwright browser E2E. On `main`, a green run deploys the backend to AWS Lambda and the frontend to Vercel, smoke-tests both, and **automatically rolls back** whichever side fails its smoke test. A manual *rollback drill* proves that path on demand ([details](docs/AWS_LAMBDA.md#continuous-deployment-test-gated-with-auto-rollback)).

## Engineering highlights
- **Zero-downtime hot-swap.** The new model is loaded and warmed up outside the lock. The swap itself replaces one immutable `(model, version, scorer)` object under an `RLock`.
- **Compiled hot path.** The sklearn pipeline is compiled to a numpy scorer, giving about 1 ms p50 server latency at 400 RPS.
- **Three loop breakers.** A Redis `NX EX` mutex, a post-run cooldown, and a baseline refresh with a per-version reference, so a rollback restores the right baseline too.
- **Self-healing.** The lock TTL frees the pipeline after a trainer crash. Stream entries are acked only after their window is processed. A Redis circuit breaker keeps inference alive. API restarts resolve the newest live pointer.
- **Calibrated statistics.** A Bonferroni-corrected KS test (19% → ~3% false-alarm rate). The gate margin and training mix were tuned by simulation sweeps (see `docs/ARCHITECTURE.md` §3).
- **Dual-mode adapters.** `StorageAdapter` (local volumes or R2) and `RetrainTriggerAdapter` (Docker or GitHub Actions) mean the same code runs locally and on Cloud Run with scale-to-zero.

## Screenshots

| | |
|---|---|
| ![Features](docs/screenshots/landing-features-dark.png) | ![Architecture](docs/screenshots/landing-architecture-dark.png) |
| ![Drift charts](docs/screenshots/app-drift-dark.png) | ![Event log](docs/screenshots/app-eventlog-dark.png) |
| ![Landing (light)](docs/screenshots/landing-hero-light.png) | ![Dashboard (light)](docs/screenshots/app-healed-light.png) |

![Hover explanations on every metric](docs/screenshots/app-tooltip-dark.png)

<p align="center"><img src="docs/screenshots/landing-mobile.png" width="280" alt="Mobile landing page"></p>
