# syntax=docker/dockerfile:1.7
# ---------------------------------------------------------------------------
# Multi-stage build for the Enterprise Multi-Agent System.
#   Stage 1 (builder): install dependencies into a wheelhouse / venv.
#   Stage 2 (runtime):  slim image, non-root user, healthcheck.
# ---------------------------------------------------------------------------

FROM python:3.11-slim AS builder

ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONDONTWRITEBYTECODE=1

WORKDIR /build

# Install into an isolated venv we can copy wholesale into the runtime image.
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

COPY pyproject.toml requirements.txt README.md ./
COPY enterprise_multi_agent ./enterprise_multi_agent

# Install runtime deps + the two default provider SDKs (anthropic, openai).
RUN pip install --upgrade pip && pip install ".[anthropic,openai]"


# ---------------------------------------------------------------------------
FROM python:3.11-slim AS runtime

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PATH="/opt/venv/bin:$PATH" \
    PORT=8080 \
    EMA_ENVIRONMENT=production \
    EMA_LOG_JSON=true

# curl is used by the container HEALTHCHECK only.
RUN apt-get update \
    && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --gid 1000 app \
    && useradd --uid 1000 --gid app --shell /bin/bash --create-home app

WORKDIR /app
COPY --from=builder /opt/venv /opt/venv
COPY enterprise_multi_agent ./enterprise_multi_agent

USER app
EXPOSE 8080

# Cloud Run/ACA inject $PORT; bind to it. Workers kept low — the workload is
# I/O-bound (LLM calls) and async, so concurrency comes from the event loop.
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD curl -fsS "http://localhost:${PORT}/health" || exit 1

CMD ["sh", "-c", "uvicorn enterprise_multi_agent.api.app:app --host 0.0.0.0 --port ${PORT} --workers 1 --timeout-keep-alive 65"]
