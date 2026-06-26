# Troubleshooting Guide

## Startup / import

**`ValidationError` for Settings on boot** — an env var has the wrong type (e.g.
`EMA_LLM_TEMPERATURE=high`). Check `.env` against [`.env.example`](../.env.example).
`EMA_LOG_LEVEL` must be one of DEBUG/INFO/WARNING/ERROR/CRITICAL.

**`LLMError: anthropic SDK not installed`** — the selected provider's SDK isn't
present. `pip install -e ".[anthropic,openai]"` (or `.[all]`), or set
`EMA_LLM_PROVIDER=mock`.

## Provider / credentials

**`LLMError: ANTHROPIC_API_KEY is required`** — provider selected but no key. Set
the key, or use `mock`. Check readiness with `GET /status` → `provider_ready`.

**Calls hang then fail after retries** — network egress blocked or wrong
`*_BASE_URL`. The factory retries 3× with exponential backoff before raising
`LLMError`; the workflow then returns `status: "error"` with the message rather
than crashing. Inspect logs for `llm_call_failed`.

**`status: "error"` in the response** — a node failed. The `trace` and the
`error` field name the failing agent (e.g. `synthesizer: …`). For provider issues
see above; for malformed model JSON the agents fall back automatically (look for
`metadata.fallback`).

## API

**422 validation_error** — body failed validation (e.g. empty `message`, or
>8000 chars). The `detail` lists the offending fields.

**404 workflow_not_found** — unknown id, or the in-memory store was reset by a
restart / different instance. History is per-instance until you back it with a
persistent `SessionStore`.

**429 rate_limited** — the optional rate limiter is enabled and the per-IP window
is exhausted. Raise the limit or back it with Redis for multi-instance setups.

## Containers / cloud

**Container unhealthy / failing healthcheck** — it must bind `$PORT` (Cloud Run /
ACA inject it). The image already does (`--port ${PORT}`). Confirm with
`docker run -p 8080:8080 -e PORT=8080 …` then `curl :8080/health`.

**Cloud Run revision won't start** — usually a missing secret binding. Ensure
`anthropic-api-key` exists in Secret Manager and the runtime SA has
`secretAccessor` (the deploy script does both). Check logs:
`gcloud run services logs read enterprise-multi-agent --region $REGION`.

**CI deploy step fails on auth** — Workload Identity Federation isn't configured.
Set repo secrets `GCP_WIF_PROVIDER`, `GCP_DEPLOYER_SA` and vars
`GCP_PROJECT_ID`, `GCP_REGION`. The `deploy` job only runs on `push` to `main`.

**High token cost** — watch `ema_llm_tokens_total`. Lower `EMA_LLM_MAX_TOKENS`,
cap `EMA_MAX_PLAN_STEPS`, route the Planner/Critic to a cheaper model, or disable
the critic loop (`EMA_ENABLE_CRITIC=false`).

## Observability

**No JSON logs locally** — `EMA_LOG_JSON=false` uses the colorized console
renderer by design. Set it `true` to mirror production.

**`/metrics` empty-ish** — counters start at zero; issue a request first, then
scrape. Tracing requires `EMA_TRACING_ENABLED=true` **and** the OTEL extras
installed, else it's a no-op by design.
