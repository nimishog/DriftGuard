# Near-$0 cloud deployment

This guide covers Google Cloud Run. For AWS, see [AWS_LAMBDA.md](AWS_LAMBDA.md) (`DRIFTGUARD_MODE=lambda`).

DriftGuard uses the same code in both deployment modes. Two adapters, `StorageAdapter` and `RetrainTriggerAdapter`, plus the Redis URL are the only things that change between them. Setting `DRIFTGUARD_MODE=cloud` switches all three.

| Layer | Local (`docker compose`) | Cloud (`DRIFTGUARD_MODE=cloud`) |
|---|---|---|
| Frontend | nginx container on :5173 | Vercel or Cloudflare Pages (static SPA) |
| Serving API | persistent Uvicorn container | **Google Cloud Run** with `min-instances=0` (scales to zero) |
| Streams, events, locks | Redis container | **Upstash** serverless Redis (`rediss://…`) |
| Drift trigger | `monitor` consumer-group worker | `InlineDriftEvaluator` inside the API, run every `DRIFTGUARD_INLINE_EVAL_EVERY` predictions |
| Ephemeral trainer | sibling container started through `docker.sock` | **GitHub Actions** job started by `repository_dispatch` (`.github/workflows/retrain.yml`) |
| Feature store + registry | named volumes | **Cloudflare R2**, using the `data/` and `models/` prefixes in one bucket ($0 egress) |
| Hot-swap sync | `POST /internal/reload` webhook | `PointerPoller` checks `driftguard:active_version` every 30 s; a cold start loads the current model from R2 |

## Why it can cost about $0
- Cloud Run scales to zero when idle. The free tier covers 2M requests a month.
- Upstash's free tier allows 10k commands a day, which is plenty for demos. Keep `stream_maxlen` small.
- R2 has a free tier with zero egress, and the model artifacts are only kilobytes.
- GitHub Actions minutes are free on public repositories, and one retrain takes about a minute of runner time.
- Vercel and Cloudflare Pages host static SPAs for free.

## Deploy

```bash
# 1. Storage + Redis
#    Create an R2 bucket (e.g. "driftguard") + API token; create an Upstash Redis database.

# 2. Seed the bucket with baseline data and Champion v1
export DRIFTGUARD_MODE=cloud DRIFTGUARD_R2_BUCKET=driftguard \
       DRIFTGUARD_R2_ENDPOINT_URL=https://<account>.r2.cloudflarestorage.com \
       DRIFTGUARD_R2_ACCESS_KEY_ID=... DRIFTGUARD_R2_SECRET_ACCESS_KEY=...
uv sync --extra cloud && uv run python -m services.bootstrap.seed

# 3. Serving API on Cloud Run (the image honours $PORT)
docker build -f docker/python.Dockerfile --target core -t <region>-docker.pkg.dev/<proj>/driftguard/api .
docker push <region>-docker.pkg.dev/<proj>/driftguard/api
gcloud run deploy driftguard-api --image <region>-docker.pkg.dev/<proj>/driftguard/api \
  --min-instances 0 --max-instances 3 --memory 1Gi --allow-unauthenticated \
  --set-env-vars DRIFTGUARD_MODE=cloud,DRIFTGUARD_ADMIN_KEY=<long random string>,DRIFTGUARD_STATUS_CACHE_SECONDS=5,DRIFTGUARD_SSE_POLL_SECONDS=2,DRIFTGUARD_REDIS_URL=rediss://...,DRIFTGUARD_R2_BUCKET=driftguard,... \
  --set-env-vars DRIFTGUARD_GITHUB_REPO=<owner>/DriftGuard,DRIFTGUARD_GITHUB_TOKEN=<fine-grained PAT: contents:write>

# 4. Trainer: add the DRIFTGUARD_* secrets listed in .github/workflows/retrain.yml to the repository.

# 5. Frontend
cd frontend && VITE_API_URL=https://driftguard-api-xxxx.run.app npm run build   # deploy dist/ to Pages or Vercel
```

## Behavioural differences to know
- **Inline evaluation is per instance.** Each Cloud Run instance windows its own traffic. The Redis lock and cooldown are global, so several instances still produce at most one retrain.
- **The swap takes up to `cloud_poll_seconds` (30 s) to propagate.** There is no reload webhook into a scaled-to-zero service. Instead, each instance compares the Redis pointer with the version it is serving.
- **Lock it down.** Set `DRIFTGUARD_ADMIN_KEY` (and the matching repository secret for the trainer). `/internal/*` and `/simulate/batch` then require the `X-DriftGuard-Key` header. Also set `DRIFTGUARD_STATUS_CACHE_SECONDS=5` and `DRIFTGUARD_SSE_POLL_SECONDS=2` to stay within Upstash's free tier.

## Redis command budget
Upstash bills per command, so the cloud images throttle the two always-on loops. One open dashboard costs about:

| Source | Local defaults | Cloud / Lambda image |
|---|---|---|
| Status polling (`/health/status`) | ~6 commands / 2 s ≈ 10.8k per hour | cached 5 s (`DRIFTGUARD_STATUS_CACHE_SECONDS`), ≈ 4.3k per hour at most |
| Live event log (SSE) | 4 XREAD per second ≈ 14.4k per hour | 1 per 2 s (`DRIFTGUARD_SSE_POLL_SECONDS`) ≈ 1.8k per hour |
| Each prediction | 2 (XADD + SET) | 2, plus about 20 per 200-prediction drift window |
| One "Severe Drift" click (400 predictions + labels) | ≈ 1.7k | ≈ 1.7k |

To lower polling further, build the frontend with `VITE_STATUS_POLL_MS=10000`. Close dashboards you aren't using: an idle backend with no open tabs issues no Redis commands at all.

