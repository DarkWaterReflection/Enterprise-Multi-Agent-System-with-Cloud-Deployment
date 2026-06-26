# Architecture Overview

## Principles

- **Layered & dependency-injected.** Each layer depends only on the interface of
  the one below. Concrete implementations are constructed at the edges
  (factories, `get_*` singletons) and injected, so every layer is unit-testable
  in isolation.
- **Provider/runtime independence.** Business logic depends on abstractions
  (`BaseLLM`, `VectorStore`, `SessionStore`, `Tool`), never on a vendor SDK or on
  LangGraph internals.
- **Fail soft.** Every agent and node has a typed fallback; a single failure
  degrades the result, it does not crash the request.
- **Observable by construction.** Logging, metrics, and tracing are cross-cutting
  and wired once, not sprinkled through business code.

## Layer map

```
┌──────────────────────────────────────────────────────────────────────┐
│ api/            FastAPI: routing, validation, error envelope, SSE,     │
│                 request-id + metrics middleware                        │
├──────────────────────────────────────────────────────────────────────┤
│ services/       Orchestrator — owns the compiled graph, runs workflows,│
│                 records history. The only thing the API talks to.      │
├──────────────────────────────────────────────────────────────────────┤
│ graph/          LangGraph StateGraph: state schema, nodes, routing,    │
│                 builder (checkpointer, HITL, visualization)            │
├──────────────────────────────────────────────────────────────────────┤
│ agents/         Pure agents (planner/researcher/synthesizer/critic).   │
│                 No graph or HTTP knowledge.                            │
├──────────────────────────────────────────────────────────────────────┤
│ llm/            BaseLLM interface + factory + providers (incl. mock).  │
│ retrieval/  memory/  tools/   — swappable capability providers         │
├──────────────────────────────────────────────────────────────────────┤
│ config/ (typed settings)     monitoring/ (logs, metrics, tracing)      │
│                              cross-cutting, used by all layers          │
└──────────────────────────────────────────────────────────────────────┘
```

## Key seams (Protocols / interfaces)

| Seam | Interface | Default impl | Production swap |
| --- | --- | --- | --- |
| LLM | `llm/base.py::BaseLLM` | `mock` / Anthropic | any of 6 providers |
| Retrieval | `retrieval::VectorStore` | in-memory cosine | FAISS / Chroma / Pinecone |
| Memory | `memory::SessionStore` | in-memory | Redis / Firestore / Cosmos |
| Tools | `tools::Tool` | mock web search | Tavily / Bing / SerpAPI |
| Checkpointer | LangGraph `MemorySaver` | in-memory | Postgres / Firestore saver |

## Request lifecycle

1. **Middleware** assigns a `request_id`, binds it to the logging context, starts
   a latency timer, and records HTTP metrics.
2. **Route** validates the body into a Pydantic model and calls the
   **Orchestrator**.
3. **Orchestrator** creates initial `WorkflowState`, persists a `running` record,
   and invokes the compiled graph with `thread_id = session_id`.
4. **Graph** executes `plan → research → synthesize → critic → finalize`, each
   node appending to `trace`. Conditional edges handle errors and the revision
   loop.
5. **Orchestrator** persists the final record (answer, trace, plan, sources,
   token/latency metadata) and appends the assistant turn to session history.
6. **Route** serializes the typed response; middleware finalizes metrics and
   attaches `x-request-id` / `x-process-time-ms` headers.

## Concurrency model

The workload is I/O-bound (LLM calls), so the platform is **async end-to-end** and
scales via the event loop. Containers run a single uvicorn worker with high
`containerConcurrency`; horizontal scale is handled by Cloud Run / ACA. Independent
research steps run concurrently within a request via `asyncio.gather`.

## Why these technologies

- **LangGraph** — explicit, inspectable state machine with checkpointing and
  human-in-the-loop, superior to ad-hoc chains for multi-agent control flow.
- **FastAPI** — async, Pydantic-native validation, automatic OpenAPI.
- **pydantic-settings** — one typed, validated config object; 12-factor friendly.
- **structlog + prometheus-client** — industry-standard, low-overhead observability.
