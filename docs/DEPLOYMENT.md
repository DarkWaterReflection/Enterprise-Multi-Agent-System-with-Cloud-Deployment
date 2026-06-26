# Cloud Deployment Guide

Primary target: **Google Cloud Run**. Alternative: **Azure Container Apps**.

## Prerequisites

- `gcloud` (or `az`) CLI authenticated; billing enabled.
- An LLM provider key (e.g. `ANTHROPIC_API_KEY`). Without one the service still
  boots and serves `/health`, but workflows need a real provider (or `mock`).

## Option A — Google Cloud Run (scripted)

```bash
export PROJECT_ID=my-project REGION=us-central1 ANTHROPIC_API_KEY=sk-...
bash deployment/cloudrun/deploy.sh
```

The script is idempotent and does the following:
1. Enables `run`, `artifactregistry`, `cloudbuild`, `secretmanager` APIs.
2. Creates the Artifact Registry repo `ema`.
3. Creates a least-privilege **runtime** service account `ema-runtime@…`.
4. Stores `ANTHROPIC_API_KEY` in **Secret Manager** and grants the runtime SA
   `secretAccessor`.
5. Builds via Cloud Build and deploys to Cloud Run.
6. Curls `/health` to verify.

### Declarative alternative
Edit `PROJECT_ID` / `REGION` placeholders in
[`deployment/cloudrun/service.yaml`](../deployment/cloudrun/service.yaml), then:
```bash
gcloud run services replace deployment/cloudrun/service.yaml --region=$REGION
```

### Autoscaling & sizing
- `min-instances 0` (scale to zero) → no cost when idle; `max-instances 10`.
- `containerConcurrency 40` — the app is async/I/O-bound, so one instance handles
  many concurrent requests. `startup-cpu-boost` keeps cold starts fast.
- 1 vCPU / 1 GiB is ample (LLM calls are remote). Raise memory only if you enable
  in-process FAISS with large indexes.

### IAM model
| Identity | Role | Why |
| --- | --- | --- |
| Runtime SA (`ema-runtime`) | `secretmanager.secretAccessor` | read the API key at runtime |
| Deployer SA (CI) | `run.admin`, `artifactregistry.writer`, `iam.serviceAccountUser` | build/push/deploy |
| Invokers | `run.invoker` *(or `--allow-unauthenticated` for a public demo)* | call the API |

## Option B — Azure Container Apps

```bash
export ACR=myuniqueacr ANTHROPIC_API_KEY=sk-...
bash deployment/azure/deploy.sh
```
Builds in ACR (no local Docker), deploys with a **system-assigned managed
identity**, stores the key as a Container Apps **secret**, grants the identity
`AcrPull`, and verifies `/health`. Scales 0→10 replicas on HTTP concurrency.

## Cost considerations

- **Cloud Run**: pay per request + CPU/memory-time; **$0 at idle** with scale to
  zero. The dominant cost is almost always **LLM tokens**, not compute — watch
  the `ema_llm_tokens_total` metric.
- **ACA**: similar consumption model; scale-to-zero supported (cold starts apply).
- Cost levers: smaller/cheaper models for the Planner & Critic, semantic caching,
  capping `max_plan_steps` / `llm_max_tokens`, and `min-instances 0`.

## Configuration

All via env vars (see [`.env.example`](../.env.example)); secrets via Secret
Manager / Key Vault. Key ones: `EMA_LLM_PROVIDER`, `EMA_LLM_MODEL`,
`EMA_ENVIRONMENT=production`, `EMA_LOG_JSON=true`, `EMA_ENABLE_CRITIC`,
`EMA_HITL_ENABLED`.

## Security hardening

- [x] Non-root container user, slim base image.
- [x] Secrets in a managed vault — never in images, env files, or git.
- [x] Least-privilege runtime SA / managed identity.
- [x] Keyless CI deploys via Workload Identity Federation (no long-lived JSON keys).
- [x] Input validation + payload size caps; rate-limit hook available.
- [x] Error envelope avoids leaking stack traces to clients (logged server-side).
- [ ] Add API authentication (JWT/OAuth or Cloud Run IAM) before exposing publicly.
- [ ] Put a WAF / API gateway in front for production tenants.

## Rollback

Cloud Run keeps every revision: `gcloud run services update-traffic
enterprise-multi-agent --to-revisions <REVISION>=100 --region $REGION`.
