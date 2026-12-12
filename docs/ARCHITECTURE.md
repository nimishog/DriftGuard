# DriftGuard architecture

This document covers the design decisions behind DriftGuard: the trade-offs, the failure modes it guards against, and what the test suite actually proves. For the wire contracts (endpoints, Redis keys, storage layout), see [CONTRACTS.md](CONTRACTS.md).

![Architecture](screenshots/landing-architecture-dark.png)

## 1. Two planes
| | Hot serving path | Asynchronous control plane |
|---|---|---|
| Latency budget | milliseconds | seconds to minutes |
| Components | FastAPI and Uvicorn (one process, model held in RAM) | Redis, Drift Monitor, ephemeral Trainer, registry |
| Failure policy | never fails because of the control plane | retries, TTLs and gates; it can fail without affecting serving |
| Scaling (cloud) | Cloud Run, scales to zero | GitHub Actions, Upstash, R2 |

The only coupling between the planes is:

- a fire-and-forget `XADD` from a FastAPI `BackgroundTask`, running after the response has been sent
- one webhook (`POST /internal/reload`) in the other direction
- the Redis live pointer, which the API reads only at startup and when polling

## 2. Design patterns

### Zero-downtime hot-swap (`services/serving_api/app/hotswap.py`)
1. `registry.load_model(v)`: disk I/O and unpickling, with **no lock held**.
2. `compile_scorer(model)`: compiles the sklearn pipeline into a numpy closure. This is the per-request fast path and is about 50× faster than calling `predict_proba` on a DataFrame.
3. Warm-up: `predict_proba` plus the scorer run on fixed rows. A schema-incompatible model raises `IncompatibleModelError`, the endpoint returns 409, and the old model keeps serving.
4. `with RLock: self._served = Served(model, version, scorer)`. Swapping this single immutable object means a request can never pair model v1 with the label "v2".

Each request reads `self._served` once. A request already in flight keeps the old object until it finishes. The tests check this in three ways:

- 8 reader threads run during 50 back-to-back swaps
- 16 client threads send 200 HTTP requests across a reload
- a test proves that `load_model` completes while another thread holds the swap lock

The k6 run checks the same thing at 400 RPS.

### Atomic promotion (`driftguard/registry.py`, `adapters/storage.py`)
Every write goes to `<key>.tmp`, is fsynced, and is then moved into place with `os.replace()`. This is an atomic rename on POSIX. `history.json` is written first and `active_model.json` last, so the pointer flip is the commit point. A crash between the two steps leaves a history entry pointing to an unpromoted artifact, which is harmless. It never leaves a dangling pointer.

### Docker-out-of-Docker (`driftguard/adapters/trigger.py`)
The monitor mounts `/var/run/docker.sock` and calls `containers.run(...)` to start the trainer as a **sibling** container on `driftguard_net`. The call sets:

- `mem_limit="2g"`
- `nano_cpus=2_000_000_000`
- `auto_remove=True`
- the named volumes, mounted `rw`
- the label `driftguard.job_id`

An integration test inspects the container while it is running to confirm these limits, then asserts that no container is left behind.

### Preventing infinite retraining loops
| Safeguard | Mechanism | Test |
|---|---|---|
| Distributed mutex | `SET retraining_lock <job> NX EX 600`; release is a compare-and-delete Lua script | unit `test_locks.py`, integration `test_burst_of_drift_spawns_exactly_one_trainer` |
| Cooldown | `driftguard:last_deploy_ts` is set at the end of **every** trainer run, including rejected ones | `test_cooldown*`, `test_drift_during_cooldown_is_skipped` |
| Baseline refresh | on promotion the trainer writes `reference.parquet` and `references/reference_v{N}.parquet` from the drifted window | integration step 5: the same drift no longer triggers a retrain |
| Per-version reference | the monitor compares traffic against the reference **of the live version**, so a rollback restores the old baseline | `test_compares_against_reference_of_active_version` |

### Self-healing
- **Trainer crashes mid-run.** The lock's TTL expires on its own. The integration test kills the container and waits for the pipeline to recover.
- **Training throws.** A `finally` block marks the cooldown and releases the lock (compare-and-delete).
- **API restarts.** Startup resolves the newest of the Redis pointer and `active_model.json`, chosen by `promoted_at`. A corrupt or dangling pointer falls back to the file.
- **Redis goes down.** `GuardedRedis` opens a circuit breaker after the first failure. Telemetry is skipped and `/predict` keeps answering, with no 4-second redis-py retry stalls.
- **Monitor crashes.** Stream entries are only `XACK`ed after their window has been processed, and the pending backlog is replayed on restart.

## 3. Statistics
- **KS test** (`scipy.stats.ks_2samp`) on each continuous feature. With 4 features at α = 0.05 each, a clean window would raise a false alarm 1 − 0.95⁴ ≈ 19% of the time. DriftGuard therefore applies a **Bonferroni** correction (p < 0.0125 per feature) so the family-wise α is 0.05. Measured FPR: see the benchmarks.
- **PSI** on the categorical channel and on the quantile-binned hour, with ε-smoothing. A PSI of 0.10 or more is a warning; 0.25 or more is an alert.
- **Labels make correction possible.** Detection needs no labels, but *fixing* concept drift (a change in P(y|x)) does. The simulator plays the oracle: it posts delayed ground truth to `/feedback`, the trainer joins those labels onto the archived window, and the champion and challenger are scored on the same holdout.
- **Training mix.** The historical baseline is capped at **10% of the total sample weight**. With the earlier per-row weight of 0.05, 4,000 old-regime rows out-voted 160 new ones, and recovery reached only 0.74 accuracy. With the cap it reaches 0.94. This was found during integration testing.
- **Gate margin.** A 40-sample holdout makes F1 noisy (±0.04). A sweep set the margin at ΔF1 ≥ 0.03: needless promotions on clean windows drop from 17% to 4%, while challengers under severe drift are still promoted 100% of the time.

## 4. The read-only registry vs. rollback
The API mounts the registry `:ro`, so it cannot write `active_model.json` during a rollback. Instead, a rollback flips the **Redis live pointer**, which is the source of truth for what is being served. The next trainer run reconciles the file from the pointer. Cloud mode uses the same pointer, through polling, so local and cloud behave the same way.

## 5. Test pyramid
| Layer | Count | Runs in |
|---|---|---|
| Unit (pure Python, fakeredis, moto) | ~130 | ~10 s |
| API (FastAPI TestClient, fakeredis, tmp storage) | ~60 | ~10 s |
| Frontend (Vitest, RTL, MSW) | 34 | ~3 s |
| Integration (real docker-compose stack, real DooD trainer) | 10 | ~2 min |
| E2E (Playwright in the official image) | 2 + screenshots | ~2 min |
| Bench contracts | 2 | ~5 s |

The whole suite was written first, as Phase 1 (commit `test: full red test suite`). Every later phase turned one slice of it green.
