# Deploying to AWS Lambda (scale to zero)

`DRIFTGUARD_MODE=lambda` runs the unmodified FastAPI app on AWS Lambda behind a Function URL. It is billed per request and costs nothing while idle.

| Layer | AWS Lambda mode |
|---|---|
| Serving API | Lambda container image using the **AWS Lambda Web Adapter**, which runs Uvicorn as-is, behind a **Function URL** with response streaming |
| Feature store + registry | **S3**: one bucket with `data/` and `models/` prefixes, accessed with IAM role credentials |
| Streams, events, locks, live pointer | **Upstash** serverless Redis (`rediss://…`) |
| Drift detection | inline, every `DRIFTGUARD_INLINE_EVAL_EVERY` predictions, inside the request |
| Ephemeral trainer | **GitHub Actions** started by `repository_dispatch` (`.github/workflows/retrain.yml`) |
| Frontend | S3 + CloudFront, Cloudflare Pages or Vercel (static SPA) |

## What changes on Lambda, and why
Lambda **freezes the execution environment as soon as a response is returned**, so three behaviours change. Each one is covered by `tests/api/test_lambda_mode.py`.

1. **Telemetry is synchronous.** FastAPI `BackgroundTasks` run after the response, and Lambda may freeze the sandbox before they get to run. In lambda mode, the `feature_stream` XADD and the inline drift evaluation run *before* the response is returned. This adds about one Upstash round-trip, typically 5–30 ms, depending on the region.
2. **The live pointer is checked on requests, not by a poller thread.** A background thread would be frozen between invocations. Instead, `/predict` and `/health/status` check the Redis live pointer, throttled by `DRIFTGUARD_POINTER_CHECK_SECONDS` (default 5 s), and hot-swap through the same atomic path as before. A failed check never breaks inference.
3. **SSE streams are bounded.** Through a Function URL with `RESPONSE_STREAM`, Server-Sent Events work, but an invocation must end. `DRIFTGUARD_SSE_MAX_SECONDS` (25 s in the image) closes each stream. The dashboard's `EventSource` reconnects and resumes from `last_id`, so no events are lost.

## Redis command budget
Upstash bills per command, so the cloud images throttle the two always-on loops. One open dashboard costs about:

| Source | Local defaults | Cloud / Lambda image |
|---|---|---|
| Status polling (`/health/status`) | ~6 commands / 2 s ≈ 10.8k per hour | cached 5 s (`DRIFTGUARD_STATUS_CACHE_SECONDS`), ≈ 4.3k per hour at most |
| Live event log (SSE) | 4 XREAD per second ≈ 14.4k per hour | 1 per 2 s (`DRIFTGUARD_SSE_POLL_SECONDS`) ≈ 1.8k per hour |
| Each prediction | 2 (XADD + SET) | 2, plus about 20 per 200-prediction drift window |
| One "Severe Drift" click (400 predictions + labels) | ≈ 1.7k | ≈ 1.7k |

To lower polling further, build the frontend with `VITE_STATUS_POLL_MS=10000`. Close dashboards you aren't using: an idle backend with no open tabs issues no Redis commands at all.

## Cost (demo traffic)
| Item | Free tier / price | Expected |
|---|---|---|
| Lambda | 1M requests and 400k GB-s per month free | **$0**. At 1 GB memory and ~5 ms of compute per prediction, a month of demo traffic stays well under the limit. |
| Function URL | free | $0 |
| S3 | pennies per GB; artifacts are a few KB, windows a few KB each | < $0.05 a month |
| Upstash Redis | 10k commands per day free | $0 at demo volume. Lower `DRIFTGUARD_STREAM_MAXLEN` and use the simulator sparingly. |
| GitHub Actions | free on public repositories | $0 |
| ECR | 500 MB per month free for 12 months, then $0.10 per GB-month | the ~1 GB image costs about $0.10 a month after the free year |

**The trade-off is cold starts.** After the function has been idle, importing scipy, scikit-learn and pandas takes about **3–6 s**. Warm requests stay in the millisecond range. If a demo needs instant responses, set provisioned concurrency to 1, which is no longer $0. Alternatively, ping `/health/status` before you present.

## One-command deploy (`deploy/aws.sh`)
The repository includes an idempotent script that performs every step below. It reads secrets from the git-ignored `deploy/.env.deploy` and never prints them.

```bash
# deploy/.env.deploy needs DRIFTGUARD_REDIS_URL (rediss://...) and DRIFTGUARD_GITHUB_TOKEN
deploy/aws.sh infra    # private S3 bucket, ECR, Lambda role, GitHub OIDC trainer role, admin key
deploy/aws.sh seed     # baseline data + Champion v1 into S3
deploy/aws.sh image    # build + push the Lambda image
deploy/aws.sh lambda   # function + streaming Function URL
deploy/aws.sh github   # repo variables/secrets for the retrain workflow
deploy/aws.sh cors https://<project>.vercel.app
deploy/aws.sh smoke    # GET /health/status
deploy/aws.sh destroy  # remove everything
```

The trainer authenticates to AWS with **GitHub OIDC**, not stored access keys. The script trusts the subject prefix your repository actually uses, read from `repos/<owner>/<repo>/actions/oidc/customization/sub`. That includes GitHub's *immutable subject* format, `repo:<owner>@<id>/<repo>@<id>:…`, which the classic `repo:<owner>/<repo>:*` pattern does not match.

Measured on the live deployment (ap-south-1, 5 recovery runs, `make bench-cloud`): a 400-sample severe batch completes inside one invocation; detection plus trainer dispatch takes 1.2 s; the GitHub Actions runner boots and trains in 35.4 s; the hot-swap takes 1.4 s. End-to-end recovery is **37.9 s** on average. A cold start takes 5.1 s at 1024 MB, and a warm prediction is ~51 ms round trip from a client in India (0.09 ms of server-side inference).

## Continuous deployment (test-gated, with auto-rollback)
`.github/workflows/ci.yml` runs on every push and pull request:

| Gate | Checks |
|---|---|
| Python | ruff lint, mypy type check, unit + API tests with coverage |
| Frontend | TypeScript type check, Vitest tests, production build |
| Integration + E2E | full docker-compose stack, integration tests with the real Docker-out-of-Docker trainer, then a Playwright browser run (landing → dashboard → severe drift → v2 live) |

On `main`, and **only if every gate passes**, both halves deploy in parallel:

- **Backend.** CI records the live Lambda image, builds and pushes a new image tagged with the commit SHA, updates the function, then runs `deploy/smoke.sh backend` (health check plus a real prediction, tolerant of cold starts). If the smoke test fails, it **rolls back to the recorded image**, re-runs the smoke test, and marks the run failed.
- **Frontend.** CI records the live Vercel deployment, then builds, deploys and **explicitly promotes** the new one. Promotion is needed because Vercel stops auto-assigning the production domain after any rollback. It then runs `deploy/smoke.sh frontend` (`/`, `/app` and the JS bundle). If the smoke test fails, it **re-promotes the previous deployment**.
- **Rollback drill.** In **Actions → CI/CD → Run workflow**, tick *rollback_drill* to force both smoke tests to fail and watch the rollbacks happen.

Pull requests and `feat/**` branches run the gates but never deploy. **Dependabot** (`.github/dependabot.yml`) opens one weekly PR per ecosystem with grouped **minor and patch** updates for Python (uv), npm and GitHub Actions, plus Docker base images. Major npm/Python upgrades (e.g. React 19, Tailwind 4, Vite 8) are skipped and done as deliberate migrations. Docker updates are kept on Python <3.13, Node LTS, and the Playwright image pinned with its library. Like any change, they deploy only once merged and green. Vercel's own Git auto-deploy is disconnected, because it would bypass the tests.

AWS access uses the OIDC role `driftguard-github-deployer`, which can only push this ECR repository and update this function, and is assumable only from `main`. The frontend deploy needs the `VERCEL_TOKEN` secret (`deploy/aws.sh github`).

## Deploy manually

```bash
export AWS_REGION=us-east-1 ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
export BUCKET=driftguard-$ACCOUNT REPO=driftguard-api

# 1. S3 bucket + seed baseline data and Champion v1 into it
aws s3 mb s3://$BUCKET
DRIFTGUARD_MODE=lambda DRIFTGUARD_S3_BUCKET=$BUCKET uv run python -m services.bootstrap.seed

# 2. Upstash: create a Redis database and copy its rediss:// URL into $REDIS_URL

# 3. Build + push the Lambda image (target "lambda" adds the Lambda Web Adapter)
aws ecr create-repository --repository-name $REPO
aws ecr get-login-password | docker login --username AWS --password-stdin $ACCOUNT.dkr.ecr.$AWS_REGION.amazonaws.com
docker build -f docker/python.Dockerfile --target lambda --platform linux/amd64 \
  -t $ACCOUNT.dkr.ecr.$AWS_REGION.amazonaws.com/$REPO:latest .
docker push $ACCOUNT.dkr.ecr.$AWS_REGION.amazonaws.com/$REPO:latest

# 4. Execution role: basic logs + S3 read/write on the bucket
aws iam create-role --role-name driftguard-lambda \
  --assume-role-policy-document '{"Version":"2012-10-17","Statement":[{"Effect":"Allow","Principal":{"Service":"lambda.amazonaws.com"},"Action":"sts:AssumeRole"}]}'
aws iam attach-role-policy --role-name driftguard-lambda \
  --policy-arn arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole
aws iam put-role-policy --role-name driftguard-lambda --policy-name s3 --policy-document \
  "{\"Version\":\"2012-10-17\",\"Statement\":[{\"Effect\":\"Allow\",\"Action\":[\"s3:GetObject\",\"s3:PutObject\",\"s3:DeleteObject\",\"s3:ListBucket\"],\"Resource\":[\"arn:aws:s3:::$BUCKET\",\"arn:aws:s3:::$BUCKET/*\"]}]}"

# 5. Function + streaming Function URL
aws lambda create-function --function-name driftguard-api --package-type Image \
  --code ImageUri=$ACCOUNT.dkr.ecr.$AWS_REGION.amazonaws.com/$REPO:latest \
  --role arn:aws:iam::$ACCOUNT:role/driftguard-lambda --memory-size 1024 --timeout 30 \
  --environment "Variables={DRIFTGUARD_S3_BUCKET=$BUCKET,DRIFTGUARD_REDIS_URL=$REDIS_URL,DRIFTGUARD_ADMIN_KEY=<long random string>,DRIFTGUARD_GITHUB_REPO=<owner>/DriftGuard,DRIFTGUARD_GITHUB_TOKEN=<fine-grained PAT>,DRIFTGUARD_CORS_ORIGINS=https://<your-frontend>}"
aws lambda create-function-url-config --function-name driftguard-api --auth-type NONE --invoke-mode RESPONSE_STREAM
aws lambda add-permission --function-name driftguard-api --statement-id url --action lambda:InvokeFunctionUrl \
  --principal '*' --function-url-auth-type NONE

# 6. Trainer: in the GitHub repo set variable DRIFTGUARD_MODE=lambda and secrets
#    DRIFTGUARD_REDIS_URL, DRIFTGUARD_ADMIN_KEY, DRIFTGUARD_API_URL, and variables DRIFTGUARD_S3_BUCKET,
#    AWS_REGION, AWS_ROLE_ARN (an IAM role trusted via GitHub OIDC; see deploy/aws.sh infra).

# 7. Frontend: see "Frontend on Vercel" below
```

Avoid putting the GitHub token in plain environment variables for anything beyond a demo. Store it in **SSM Parameter Store** or **Secrets Manager** instead.

## Frontend on Vercel
`frontend/vercel.json` configures the Vite build and rewrites every route to `index.html`, so refreshing or deep-linking `/app` works.

1. In Vercel, use **Add New → Project** and import the GitHub repository.
2. Set **Root Directory** to `frontend`. Vercel detects the Vite framework, `npm run build` and the `dist` output.
3. Under **Environment Variables** (Production), set:
   - `VITE_API_URL`: the Lambda Function URL, with no trailing slash
   - `VITE_STATUS_POLL_MS`: `5000`
   - `VITE_GITHUB_URL`: your repository URL (optional)
4. Deploy, then add the resulting `https://<project>.vercel.app` to the Lambda's `DRIFTGUARD_CORS_ORIGINS`. Separate several origins with commas.
5. Open `/app`, click the key icon, and paste `DRIFTGUARD_ADMIN_KEY`.

Or deploy from the CLI: `cd frontend && npx vercel --prod`.

## Security notes
- **Always set `DRIFTGUARD_ADMIN_KEY` on a public URL.** It protects `/internal/reload`, `/internal/rollback` and `/simulate/batch` (401 without the `X-DriftGuard-Key` header). Paste the key into the dashboard's key icon to use the simulator and rollback. Prediction and the read-only dashboard stay public.
- Keep the S3 bucket private. Only the Lambda role and the trainer's IAM identity should be able to access it.
