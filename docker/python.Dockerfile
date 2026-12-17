# Shared dependency layers for every Python component; two thin targets on top.
FROM python:3.15-slim AS deps
COPY --from=ghcr.io/astral-sh/uv:0.5.9 /uv /usr/local/bin/uv
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 UV_SYSTEM_PYTHON=1 UV_COMPILE_BYTECODE=1
WORKDIR /app
COPY pyproject.toml ./
RUN uv pip install --no-cache -r pyproject.toml --extra cloud  # boto3: S3 (Lambda) / R2 (Cloud Run)

FROM deps AS core
COPY driftguard ./driftguard
COPY services ./services
RUN mkdir -p /app/data /app/models
EXPOSE 8000 9100
# $PORT lets the same image run on Cloud Run (PORT=8080) and locally (8000)
CMD ["sh", "-c", "exec uvicorn services.serving_api.app.asgi:app --host 0.0.0.0 --port ${PORT:-8000} --no-access-log"]

# Ephemeral trainer: same code, runs once and exits (spawned by the monitor via docker.sock)
FROM core AS trainer
CMD ["python", "-m", "services.trainer.train"]

# AWS Lambda: same app, run unchanged under the AWS Lambda Web Adapter (response streaming
# keeps SSE working through a Function URL). Deploy guide: docs/AWS_LAMBDA.md
FROM core AS lambda
COPY --from=public.ecr.aws/awsguru/aws-lambda-adapter:0.8.4 /lambda-adapter /opt/extensions/lambda-adapter
ENV DRIFTGUARD_MODE=lambda \
    PORT=8000 \
    AWS_LWA_INVOKE_MODE=response_stream \
    AWS_LWA_READINESS_CHECK_PATH=/health/status \
    DRIFTGUARD_SSE_MAX_SECONDS=25 \
    DRIFTGUARD_SSE_POLL_SECONDS=2 \
    DRIFTGUARD_STATUS_CACHE_SECONDS=5 \
    DRIFTGUARD_MAX_SIMULATE_N=1000 \
    HOME=/tmp
CMD ["sh", "-c", "exec uvicorn services.serving_api.app.asgi:app --host 0.0.0.0 --port ${PORT} --no-access-log"]
