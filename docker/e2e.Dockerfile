# Browser test runner: official Playwright image (Chromium + system deps) + project deps.
FROM mcr.microsoft.com/playwright/python:v1.49.1-noble
COPY --from=ghcr.io/astral-sh/uv:0.5.9 /uv /usr/local/bin/uv
ENV UV_SYSTEM_PYTHON=1 UV_BREAK_SYSTEM_PACKAGES=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /work
COPY pyproject.toml ./
RUN uv pip install --no-cache -r pyproject.toml pytest pytest-playwright==0.6.2 playwright==1.49.1 fakeredis[lua] hypothesis freezegun respx pytest-timeout pytest-asyncio
