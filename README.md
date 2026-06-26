# Enterprise Multi-Agent System

A **production-grade, cloud-native multi-agent AI platform**. Specialized agents
— **Planner → Research → Synthesizer**, with an optional **Critic** revision
loop — collaborate through a persistent, observable [LangGraph](https://langchain-ai.github.io/langgraph/)
state machine and are exposed as a versioned **FastAPI** REST API, containerized
and deployable to **Google Cloud Run** (or Azure Container Apps).

> **Runs offline out of the box.** A deterministic `mock` LLM provider drives the
> entire workflow with zero API keys, so the test suite, CI, and local demos work
> with no network. Switch to Anthropic / OpenAI / Gemini / Azure / Ollama /
> OpenRouter by changing **one environment variable**.

```
            ┌─────────┐     ┌──────────┐     ┌─────────────┐     ┌────────┐
  query ──▶ │ Planner │ ──▶ │ Research │ ──▶ │ Synthesizer │ ──▶ │ Critic │ ──▶ answer
            └─────────┘     └────┬─────┘     └─────────────┘     └───┬────┘
                                 │ (parallel steps)      revise ◀────┘ (bounded loop)
```

---

## Quickstart

```bash
# 1. Install (offline mock provider needs no keys)
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -e ".[dev]"

# 2. Run the test suite (deterministic, offline)
EMA_LLM_PROVIDER=mock pytest -q

# 3. Run the API
make run          # or: uvicorn enterprise_multi_agent.api.app:app --reload --port 8080
#   → http://localhost:8080/docs        (interactive OpenAPI)
#   → http://localhost:8080/health

# 4. One-shot from the CLI
python -m enterprise_multi_agent ask "Compare FAISS and Chroma for production RAG."

# 5. Use a real provider
export EMA_LLM_PROVIDER=anthropic EMA_LLM_MODEL=claude-opus-4-8 ANTHROPIC_API_KEY=sk-...
```

```bash
# Call the API
curl -s localhost:8080/chat -H 'content-type: application/json' \
  -d '{"message":"Explain retrieval-augmented generation in one paragraph."}' | jq
```

---

This README doubles as the solution document, in the requested order. Deep dives
live under [`docs/`](docs/).

1. [Executive Summary](#1-executive-summary)
2. [Solution Architecture](#2-solution-architecture)
3. [LangGraph Workflow Design](#3-langgraph-workflow-design)
4. [Agent Specifications](#4-agent-specifications)
5. [API Design](#5-api-design)
6. [Folder Structure](#6-folder-structure)
7. [Docker Configuration](#7-docker-configuration)
8. [Cloud Deployment](#8-cloud-deployment)
9. [CI/CD Pipeline](#9-cicd-pipeline)
10. [Testing Strategy](#10-testing-strategy)
11. [Monitoring & Observability](#11-monitoring--observability)
12. [Security Considerations](#12-security-considerations)
13. [Implementation Roadmap](#13-implementation-roadmap)
14. [Future Enhancements](#14-future-enhancements)

---

## 1. Executive Summary

The platform answers complex requests by **decomposing → researching →
synthesizing → critiquing**. It is engineered to the standard expected of an AI /
Platform / MLOps team:

| Pillar | What ships |
| --- | --- |
| **Agent orchestration** | LangGraph state machine: conditional routing, parallel research, persistence (checkpointer), bounded retry/revision loop, optional human-in-the-loop, Mermaid visualization. |
| **Provider independence** | One `BaseLLM` interface; 6 real providers + a `mock`. Swap via `EMA_LLM_PROVIDER`. Retries + token metrics wrap every call. |
| **Production API** | FastAPI with request validation, typed responses, consistent error envelope, OpenAPI docs, rate-limiting hook, streaming (SSE). |
| **Cloud-native** | Multi-stage Docker (non-root, healthcheck), Cloud Run service + deploy script, Azure Container Apps alternative, Secret Manager integration, autoscaling. |
| **CI/CD** | GitHub Actions: lint → type-check → test+coverage → build → container smoke test → keyless deploy → health verification. |
| **Observability** | Structured JSON logs (correlated by request id), Prometheus metrics (HTTP, agent, workflow, LLM tokens), optional OpenTelemetry + LangSmith. |
| **Quality** | 22+ unit / integration / API / e2e tests, all green offline; ruff + mypy. |

## 2. Solution Architecture

Clean, layered, dependency-injected. Transport → service → graph → agents → LLM,
with config and observability as cross-cutting concerns. **Agents never import
LangGraph; the graph never imports FastAPI.** Each seam is a Protocol/interface
with a swappable implementation. Full detail + diagrams in
[`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

```
HTTP (FastAPI)  →  Orchestrator (service)  →  LangGraph workflow  →  Agents  →  LLM adapter
        │                  │                        │                   │            │
   validation,        session &              state, routing,        prompts,    provider
   errors, SSE,     workflow memory         checkpointing,         validation   factory +
   middleware                               parallelism                          retries
        └──────────────── config (typed settings)  +  monitoring (logs/metrics/tracing) ───────┘
```

## 3. LangGraph Workflow Design

A `StateGraph` over a typed `WorkflowState`. List fields (`trace`, `research`)
use `operator.add` reducers so every node **accumulates** into shared state.

- **Nodes:** `plan → research → synthesize → critic → finalize`
- **Conditional routing:** error short-circuits to `finalize`; the critic routes
  back to `synthesize` for revision until approved or the retry budget is spent.
- **Parallelism:** independent research steps run concurrently via `asyncio.gather`.
- **Persistence:** a checkpointer keys state by `session_id` (`thread_id`),
  enabling resumability and human-in-the-loop pauses (`interrupt_before`).
- **Visualization:** `GET /workflow/graph/diagram` returns live Mermaid.

See [`docs/WORKFLOW.md`](docs/WORKFLOW.md). Print it locally with
`python -m enterprise_multi_agent graph`.

## 4. Agent Specifications

| Agent | Input | Output | Responsibility |
| --- | --- | --- | --- |
| **Planner** | user query | `Plan` (ordered steps) | Intent understanding, decomposition, assignment, fallback planning |
| **Research** | plan step (+ retrieved context) | `ResearchResult` (findings, sources) | Gather, summarize, assess source quality |
| **Synthesizer** | query + research | final answer + citations | De-dupe, reconcile conflicts, cite |
| **Critic** *(advanced)* | query + draft + findings | `Critique` (approved, issues) | Review, drive bounded revision loop |

Every agent: a system prompt, a typed input, **one** validated LLM call, a typed
output, latency + token metrics, and a graceful fallback on malformed output.
Optional advanced agents (Fact-Checker, Memory, Tool-Selection, Risk, Report,
Evaluation) are scaffolded as extension points. See [`docs/AGENTS.md`](docs/AGENTS.md).

## 5. API Design

| Method | Path | Purpose |
| --- | --- | --- |
| `POST` | `/chat` | Conversational run (optional SSE streaming) |
| `POST` | `/workflow` | Run workflow, return full record (plan, trace, sources) |
| `POST` | `/execute` | Single-shot run with caller-supplied ids |
| `GET` | `/workflow/{id}` | Fetch a past run |
| `GET` | `/workflow/graph/diagram` | Mermaid visualization of the graph |
| `GET` | `/agents` | List agents and roles |
| `GET` | `/health` | Liveness probe |
| `GET` | `/status` | Readiness + config + provider-credential check |
| `GET` | `/metrics` | Prometheus exposition |
| `GET` | `/docs`, `/openapi.json` | Interactive OpenAPI |

Validated Pydantic request/response models, a consistent error envelope
(`{error, detail, request_id}`), CORS, and an in-process rate-limit dependency.
Full reference: [`docs/API.md`](docs/API.md).

## 6. Folder Structure

```
enterprise_multi_agent/
├── api/            # FastAPI app, routes, models, errors, dependencies
├── agents/         # planner/ researcher/ synthesizer/ + critic, schemas, base
├── graph/          # state, nodes, routing, builder (LangGraph)
├── llm/            # base interface, factory, providers/ (anthropic, openai, …, mock)
├── retrieval/      # optional RAG: vector store abstraction (+ in-memory default)
├── memory/         # session + workflow history store
├── tools/          # tool registry + mock web search
├── services/       # orchestrator (the façade the API calls)
├── config/         # typed settings (pydantic-settings)
└── monitoring/     # logging, metrics, tracing
deployment/         # Dockerfile, compose, cloudrun/, azure/
tests/              # unit / integration / api / load
docs/               # architecture, agents, workflow, API, deployment, troubleshooting, ruflo
.github/workflows/  # ci-cd.yml
```

## 7. Docker Configuration

Multi-stage build ([`deployment/Dockerfile`](deployment/Dockerfile)): a builder
stage installs into an isolated venv; the slim runtime stage copies only that
venv, runs as a **non-root** user, honors the injected `$PORT`, and defines a
`HEALTHCHECK`. `.dockerignore` keeps the context minimal.

```bash
make docker-build && make docker-run        # → http://localhost:8080
docker compose -f deployment/docker-compose.yml up --build   # + optional Prometheus
```

## 8. Cloud Deployment

**Primary target — Google Cloud Run** (scale-to-zero, request-billed, HTTPS by
default). One command provisions Artifact Registry, a least-privilege runtime
service account, Secret Manager, builds, deploys, and verifies health:

```bash
PROJECT_ID=my-proj REGION=us-central1 ANTHROPIC_API_KEY=sk-... \
  bash deployment/cloudrun/deploy.sh
```

Declarative alternative: `gcloud run services replace deployment/cloudrun/service.yaml`.
**Azure Container Apps** alternative: [`deployment/azure/deploy.sh`](deployment/azure/deploy.sh).
Cost notes, IAM, and autoscaling in [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md).

## 9. CI/CD Pipeline

[`.github/workflows/ci-cd.yml`](.github/workflows/ci-cd.yml):
`lint + mypy + test (coverage)` → `build image + container smoke test` →
`deploy to Cloud Run` (main only, **keyless** via Workload Identity Federation)
→ `verify /health and /status`.

## 10. Testing Strategy

Offline and deterministic via the `mock` provider. Layers: **unit** (agents, LLM
factory, parsing/fallbacks), **integration** (full graph + orchestrator +
memory), **API** (every endpoint via `TestClient`), **e2e** (CLI + container
smoke in CI), **load** (Locust). Run `make test-cov`. Details in
[`docs/LOCAL_DEVELOPMENT.md`](docs/LOCAL_DEVELOPMENT.md).

## 11. Monitoring & Observability

- **Logs:** structured JSON (structlog), auto-correlated by `request_id` /
  `session_id` / `workflow_id` via contextvars.
- **Metrics:** Prometheus at `/metrics` — HTTP rate/latency, per-agent latency &
  errors, workflow latency & outcomes, **LLM tokens by provider/model**.
- **Tracing:** optional OpenTelemetry (FastAPI auto-instrumentation) + LangSmith.
- **History:** every run persisted and retrievable at `/workflow/{id}`.

## 12. Security Considerations

Non-root container; secrets via Secret Manager / Key Vault (never in images or
git); least-privilege runtime service account; keyless CI deploys (WIF); input
validation + size caps; rate-limit hook; consistent error envelope that avoids
leaking internals; CORS allow-list. Hardening checklist in
[`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md#security-hardening).

## 13. Implementation Roadmap

1. **Foundation** — config, logging, LLM adapter + mock ✅
2. **Agents** — planner, researcher, synthesizer, critic ✅
3. **Workflow** — LangGraph state machine, routing, persistence ✅
4. **API** — FastAPI endpoints, models, errors, streaming ✅
5. **Observability** — metrics, structured logs, tracing hooks ✅
6. **Containerization & cloud** — Docker, Cloud Run, Azure ✅
7. **CI/CD** — test → build → deploy → verify ✅
8. **Hardening** — real retrieval backend, auth, persistent memory store → *next*

## 14. Future Enhancements

Persistent checkpointer (Firestore/Postgres) and session store (Redis); real
retrieval (FAISS/Chroma/Pinecone) + embeddings; API authentication (OAuth/JWT) &
per-tenant quotas; additional advanced agents (fact-checker, evaluator) wired
into the graph; LLM-as-judge evaluation harness + regression gating in CI;
multi-region + canary deploys; semantic caching to cut token cost.

---

## Ruflo Agent Swarm

This repository is structured for parallel construction by a Ruflo agent swarm —
ten specialized development agents (Architecture, the three agent developers,
LangGraph, API, Cloud, Docker/Infra, Testing/QA, Documentation), each with
defined inputs, outputs, dependencies, and success criteria. See
[`docs/RUFLO_SWARM.md`](docs/RUFLO_SWARM.md).

## License

MIT.
