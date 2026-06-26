# Ruflo Agent Swarm — Development Agent Design

This repository is structured so a **Ruflo agent swarm** can build and maintain it
in parallel. Below are the ten specialized *development* agents (distinct from the
runtime Planner/Research/Synthesizer agents), each mapped to the part of the
codebase it owns. The dependency graph defines a clean build order and clear
hand-off contracts.

> Orchestration primitives (illustrative): `swarm_init` → `agent_spawn` per role →
> `task_create`/`task_assign` against the deliverables below → `coordination_orchestrate`
> with the dependency order → `agent_health`/`progress_summary` to track to the
> success criteria.

## Build order (dependencies)

```
Architecture ─┬─▶ Planner-Dev ─┐
              ├─▶ Research-Dev ─┼─▶ LangGraph-Dev ─▶ API-Dev ─▶ Docker-Dev ─▶ Cloud-Dev
              └─▶ Synth-Dev ────┘                       │
Testing-QA  ◀───────────────(continuous, all)──────────┘
Documentation ◀─────────────(continuous, all)
```

## Agents

### 1. Architecture Agent
- **Responsibilities:** define layering, interfaces/Protocols, config schema, and
  the observability contract; own `config/`, `monitoring/`, and the seam design.
- **Inputs:** product requirements, non-functional targets.
- **Outputs:** `config/settings.py`, `monitoring/*`, `BaseLLM`/`VectorStore`/
  `SessionStore`/`Tool` interfaces, `docs/ARCHITECTURE.md`.
- **Dependencies:** none (root).
- **Success:** every downstream agent codes against stable interfaces; no layer
  violations (agents don't import graph; graph doesn't import api).

### 2. Planner Agent Developer
- **Responsibilities:** implement the Planner agent + `Plan` schema + fallback.
- **Inputs:** `BaseAgent`, `schemas.py`, mock contract.
- **Outputs:** `agents/planner/*`, planner mock branch, unit tests.
- **Dependencies:** Architecture.
- **Success:** valid plan with ≥1 research + exactly 1 synthesizer step; fallback
  covered by tests.

### 3. Research Agent Developer
- **Responsibilities:** implement the Research agent; integrate retrieval/tools.
- **Outputs:** `agents/researcher/*`, `tools/`, `retrieval/` glue, tests.
- **Dependencies:** Architecture.
- **Success:** returns findings + reliability-labelled sources; RAG context flows
  in when enabled.

### 4. Synthesizer Agent Developer
- **Responsibilities:** implement synthesis, de-dup, conflict reconciliation,
  citations, revision handling.
- **Outputs:** `agents/synthesizer/*`, tests.
- **Dependencies:** Architecture.
- **Success:** coherent cited answer; no duplicate sources; honors critic feedback.

### 5. LangGraph Workflow Agent
- **Responsibilities:** state schema, nodes, routing, checkpointing, parallelism,
  HITL, visualization.
- **Outputs:** `graph/*`.
- **Dependencies:** agents 2–4 (+ Critic).
- **Success:** end-to-end graph test green; conditional routing, revision loop,
  and persistence verified.

### 6. API Development Agent
- **Responsibilities:** FastAPI app, all endpoints, models, error envelope, SSE,
  middleware, rate-limit hook.
- **Outputs:** `api/*`, `services/orchestrator.py`.
- **Dependencies:** LangGraph.
- **Success:** all endpoints return validated responses; OpenAPI complete; API
  tests green.

### 7. Cloud Deployment Agent
- **Responsibilities:** Cloud Run (primary) + ACA (alt): registry, IAM/identity,
  secrets, autoscaling, HTTPS, deploy + health verification.
- **Outputs:** `deployment/cloudrun/*`, `deployment/azure/*`, `docs/DEPLOYMENT.md`.
- **Dependencies:** Docker.
- **Success:** one-command deploy; `/health` and `/status` pass post-deploy.

### 8. Docker & Infrastructure Agent
- **Responsibilities:** multi-stage Dockerfile, non-root, healthcheck,
  `.dockerignore`, compose, startup command honoring `$PORT`.
- **Outputs:** `deployment/Dockerfile`, `deployment/docker-compose.yml`, `.dockerignore`.
- **Dependencies:** API.
- **Success:** image builds; container passes healthcheck and a workflow smoke test.

### 9. Testing & QA Agent
- **Responsibilities:** unit/integration/API/e2e/load tests; lint/type gates; the
  deterministic mock provider that makes CI offline.
- **Outputs:** `tests/*`, `llm/providers/mock_provider.py`, coverage config.
- **Dependencies:** all (continuous).
- **Success:** suite green offline; coverage threshold met; CI gates enforced.

### 10. Documentation Agent
- **Responsibilities:** keep `README.md` (14-section solution doc) and `docs/*` in
  sync with the code; diagrams; runbooks.
- **Outputs:** `README.md`, `docs/*`.
- **Dependencies:** all (continuous).
- **Success:** every public capability is documented; commands in docs actually run.

## Coordination notes

- **Contracts over chatter:** agents integrate through the interfaces the
  Architecture agent owns; the mock provider lets every agent test in isolation.
- **Definition of done (global):** `ruff` + `mypy` clean, `pytest` green offline,
  container healthcheck passes, docs updated.
