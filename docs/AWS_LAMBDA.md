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

## Deploy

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
  --environment "Variables={DRIFTGUARD_S3_BUCKET=$BUCKET,DRIFTGUARD_REDIS_URL=$REDIS_URL,DRIFTGUARD_GITHUB_REPO=<owner>/DriftGuard,DRIFTGUARD_GITHUB_TOKEN=<fine-grained PAT>,DRIFTGUARD_CORS_ORIGINS=https://<your-frontend>}"
aws lambda create-function-url-config --function-name driftguard-api --auth-type NONE --invoke-mode RESPONSE_STREAM
aws lambda add-permission --function-name driftguard-api --statement-id url --action lambda:InvokeFunctionUrl \
  --principal '*' --function-url-auth-type NONE

# 6. Trainer: in the GitHub repo set variable DRIFTGUARD_MODE=lambda and secrets
#    DRIFTGUARD_REDIS_URL, DRIFTGUARD_S3_BUCKET, AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY, AWS_REGION
#    (an IAM user limited to the bucket; or switch the workflow to GitHub OIDC + a role).

# 7. Frontend
cd frontend && VITE_API_URL=https://<function-url-id>.lambda-url.$AWS_REGION.on.aws npm run build
aws s3 sync dist/ s3://<frontend-bucket>/   # or deploy dist/ to Cloudflare Pages / Vercel
```

Avoid putting the GitHub token in plain environment variables for anything beyond a demo. Store it in **SSM Parameter Store** or **Secrets Manager** instead.

## Security notes
- `/internal/reload` and `/internal/rollback` are unauthenticated in the demo. On a public Function URL, use `--auth-type AWS_IAM` for those routes, or front the function with API Gateway and an authorizer.
- Keep the S3 bucket private. Only the Lambda role and the trainer's IAM identity should be able to access it.
