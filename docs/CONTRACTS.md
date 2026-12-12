# DriftGuard Contracts

The test suite encodes these contracts, and the code in `driftguard/schemas.py` and `driftguard/keys.py` defines them. When you change a contract here, change those two files and the tests at the same time.

## Feature schema
| Feature | Type | Drift method |
|---|---|---|
| `amount`, `tenure`, `velocity`, `balance` | continuous float | two-sample KS (`scipy.stats.ks_2samp`), alert when p < 0.05 |
| `channel` | categorical: `web`, `mobile`, `pos`, `atm` | PSI over categories, alert when PSI ≥ 0.25, warning when PSI ≥ 0.10 |
| `hour` | int 0–23 (binned) | PSI over reference-quantile bins |

The ground-truth label is `label ∈ {0,1}`. It comes from the oracle `f1` (normal) or `f2` (after concept drift).

## Serving API (`serving-api:8000`)
| Method | Path | Request | Response |
|---|---|---|---|
| POST | `/predict` | `PredictRequest` (features, optional `request_id`) | `200 {prediction, probability, model_version, request_id, latency_ms}`. An invalid body gets `422`. |
| POST | `/feedback` | `{items:[{request_id,label}]}` | `200 {accepted}` |
| POST | `/simulate/batch` | `{mode: normal\|moderate\|severe, n, mean_shift?, var_scale?, seed?}` | `202 {job_id, mode, n, mean_shift, var_scale, regime}` |
| GET | `/health/status` | – | `{status, model_version, pipeline_state, validation_score, live_metrics{accuracy,f1,n}, latency_ms{p50,p95,p99,count}, lock{held,holder,ttl}, cooldown_remaining, redis}` |
| GET | `/metrics/drift?feature=` | – | `{feature, features[], method, threshold, latest, histogram{bins,ref,live}, trend[{ts,value,breached,window_id}]}` |
| GET | `/models` | – | `{active_version, models[{version,trigger_cause,champion_score,challenger_score,status,created_at,is_active}], latest_run}` |
| POST | `/internal/reload` | `{version?}` | `200 {version, previous_version, duration_ms}`. An unknown version gets `404`, and a model that fails warm-up gets `409`. |
| POST | `/internal/rollback` | `{version}` | `200 {version, previous_version, duration_ms}`. An unknown version gets `404`, and a version that is already active gets `409`. |
| GET | `/events/stream?last_id=&limit=` | – | `text/event-stream`. Each message is `id: <stream id>`, `event: pipeline`, `data: <Event JSON>`. |
| GET | `/metrics` | – | Prometheus text format |

### Authentication
If `DRIFTGUARD_ADMIN_KEY` is set, `POST /internal/reload`, `POST /internal/rollback` and `POST /simulate/batch` require the header `X-DriftGuard-Key: <key>`. Without it they return `401` with `WWW-Authenticate: DriftGuard-Key`. Every other endpoint is public. When no key is set (the local default), all endpoints are open.

## Redis
| Key | Type | Writer → Reader | Notes |
|---|---|---|---|
| `feature_stream` | Stream | API → Monitor | `XADD MAXLEN ~ 10000`. Field `data` holds JSON `{request_id, features{}, prediction, probability, latency_ms, model_version, ts}`. |
| `label_stream` | Stream | API (/feedback) → anyone | field `data` holds JSON `{request_id,label,ts}` |
| `driftguard:label:{rid}` | String (EX 86400) | API → Trainer | delayed ground truth |
| `driftguard:pred:{rid}` | String (EX 86400) | API → API | prediction lookup used for live accuracy |
| `driftguard:feedback:recent` | List of `"pred,label"` (≤ 500) | API | rolling live accuracy and F1 |
| `drift_monitor` | consumer group on `feature_stream` | Monitor | XREADGROUP + XACK |
| `pipeline_events` | Stream (MAXLEN ~ 5000) + Pub/Sub `pipeline_events:pubsub` | all → SSE | field `data` holds the Event JSON |
| `retraining_lock` | String | Monitor (acquire `SET NX EX 600`) → Trainer (release by compare-and-delete) | value = job_id |
| `driftguard:last_deploy_ts` | String (float) | Trainer | start of the cooldown window. Set at the end of **any** trainer run. |
| `driftguard:active_version` | String JSON `ActivePointer` | Trainer, API reload/rollback | **live pointer**, which takes precedence over `active_model.json` |
| `driftguard:pipeline_state` | String | all | `Healthy`, `Drift Detected`, `Retraining` or `Hot-Swapping` |
| `driftguard:drift:latest` | String JSON `DriftReport` | Monitor → API | |
| `driftguard:drift:history:{feature}` | List of JSON `{ts,window_id,value,breached}` (newest first, ≤ 100) | Monitor → API | |

## Event envelope
`{ts: float, tag: STREAM|DRIFT|DOCKER|GATE|SERVE, type: str, message: str, payload: {}}`

| Event `type` | Tag | Emitted by |
|---|---|---|
| `window_evaluated` | STREAM | Monitor |
| `drift_detected` | DRIFT | Monitor |
| `retrain_deferred` | DRIFT | Monitor (drifted window parked until its labels arrive) |
| `retrain_skipped` | DRIFT | Monitor (cooldown, lock held, no labels within the grace period, or covered by another window's decision) |
| `trainer_spawned` / `trainer_spawn_failed` | DOCKER | Monitor |
| `training_started` | DOCKER | Trainer |
| `challenger_promoted` / `challenger_rejected` / `training_failed` | GATE | Trainer |
| `model_reloaded` / `model_rollback` / `reload_failed` | SERVE | API |

## Storage layout
**`data_store` → `/app/data`.** Mounted `rw` on the Monitor and the Trainer; not mounted on the API.

- `baseline_train.parquet`: features + label
- `reference.parquet`: features of the current reference distribution
- `references/reference_v{N}.parquet`: the reference for each model version, used after a rollback
- `batches/batch_<ts>_<id>.parquet`: archived windows with `request_id`, features, `prediction`, `model_version`, `ts` and `label` (NaN when the label is unknown)

**`model_registry` → `/app/models`.** Mounted `ro` on the API and Monitor, `rw` on the Trainer.

- `model_v{N}.joblib`: immutable artifacts, written as `.tmp` and then `os.replace`
- `active_model.json`: `{active_version, previous_version, artifact_path, validation_score, promoted_at}`
- `history.json`: `[{version, trigger_cause, champion_score, challenger_score, status: Active|Archived|Rejected, created_at, metrics}]`

### Resolving the read-only registry vs. rollback
The API cannot write to `model_registry`. A rollback therefore writes the Redis live pointer and then hot-swaps. The next trainer run reconciles `active_model.json` from that pointer. At startup the API resolves the active model like this: if the Redis pointer is valid and its artifact exists, use it; otherwise use `active_model.json`.

## Trainer container
- Image: `driftguard-trainer:latest`
- Network: `driftguard_net`
- Limits: `mem_limit="2g"`, `nano_cpus=2_000_000_000`, `auto_remove=True`
- Volumes: `driftguard_data_store:/app/data:rw` and `driftguard_model_registry:/app/models:rw`
- Environment: `JOB_ID`, `TARGET_VERSION`, `WINDOW_PATH`, `TRIGGER_CAUSE`, plus `DRIFTGUARD_*` settings
- Label: `driftguard.job_id=<job_id>`

Gate: the challenger is promoted only if `challenger_f1 - champion_f1 >= gate_margin` (default 0.03; at a 40-sample holdout this gives about 4% unnecessary promotions on clean windows and 100% promotion under severe drift). Both models are scored on the same holdout set, which is drawn from the drifted window.

## Frontend test ids
The Vitest and Playwright suites look up these `data-testid` hooks.

| Page | Test ids |
|---|---|
| Landing (`/`) | `cta-launch` (link to `/app`), `features`, `feature-card` (×6), `architecture`, `how-it-works`, `benchmark-strip`, `benchmark-stat`, `theme-toggle` |
| Mission Control (`/app`) | `nav-home`, `status-banner` (`aria-busy` while loading), `model-badge`, `state-pill` (`data-tone` = healthy, drift, retrain or swap), `live-f1`, `latency-p50`, `latency-p95`, `lock-status` |
| Simulator | `btn-normal` (n=200), `btn-moderate` (n=400), `btn-severe` (n=400), `btn-custom`, `slider-mean-shift`, `slider-var-scale`, `predict-submit`, `predict-result` |
| Drift | `drift-panel`, `feature-select`, `drift-method`, `drift-histogram`, `drift-trend` (the dashed `ReferenceLine` marks the threshold) |
| Registry | `registry-panel`, `registry-table`, `rollback-{version}`, `champion-challenger` |
| Log | `event-log-panel`, `event-log`, `event-row` (contains `[data-tag]` and a `<time>`) |

The selected theme is stored in `localStorage["driftguard-theme"]` (`dark` or `light`) and applied as `<html data-theme>`.
