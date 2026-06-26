# LangGraph Workflow Design

## State

`graph/state.py::WorkflowState` is a `TypedDict`. List fields use the
`operator.add` reducer so nodes **accumulate** into them:

| Field | Reducer | Meaning |
| --- | --- | --- |
| `query`, `session_id`, `workflow_id` | replace | inputs |
| `plan` | replace | serialized `Plan` |
| `research` | **add** | accumulated `ResearchResult`s |
| `draft`, `sources`, `critique`, `revision_count` | replace | synthesis artifacts |
| `answer`, `status`, `error` | replace | outputs |
| `trace` | **add** | per-node execution records |

## Topology

```mermaid
graph TD
    START --> plan
    plan -->|ok| research
    plan -->|error| finalize
    research -->|ok| synthesize
    research -->|error| finalize
    synthesize -->|critic enabled| critic
    synthesize -->|critic disabled| finalize
    critic -->|approved or budget spent| finalize
    critic -->|needs revision| synthesize
    finalize --> END
```

Get the live diagram: `GET /workflow/graph/diagram` or
`python -m enterprise_multi_agent graph`.

## Routing logic — `graph/routing.py`

- `after_plan` / `after_research` — short-circuit to `finalize` on `status==error`.
- `after_synthesize` — go to `critic` if `enable_critic`, else `finalize`.
- `after_critic` — `finalize` when approved **or** `revision_count >=
  max_agent_retries`; otherwise back to `synthesize` (bounded revision loop).

## Required capabilities ✔

| Capability | How |
| --- | --- |
| Conditional routing | `add_conditional_edges` with the functions above |
| Parallel execution | research steps via `asyncio.gather` (toggle `enable_parallel_research`) |
| State persistence | compiled with a checkpointer keyed by `thread_id = session_id` |
| Error recovery | per-node try/except → `status=error` → routed straight to `finalize` |
| Retry logic | LLM-level (tenacity in the factory) **and** workflow-level (critic loop) |
| Human-in-the-loop | `interrupt_before=["synthesize"]` when `EMA_HITL_ENABLED=true` |
| Visualization | `render_mermaid()` / diagram endpoint |
| Sequential & branching | linear plan→…→finalize with branch points at plan/research/critic |

## Execution modes

- **Buffered:** `Orchestrator.run()` → `graph.ainvoke()` → full record.
- **Streaming:** `Orchestrator.stream()` → `graph.astream()` → per-node updates,
  surfaced as Server-Sent Events on `POST /chat` with `"stream": true`.

## Human-in-the-loop

With `EMA_HITL_ENABLED=true`, the graph pauses before `synthesize`. The
checkpointer holds state under the session's `thread_id`; a client inspects the
research, then resumes by re-invoking the graph with the same `thread_id` (and,
in a fuller build, a `Command(resume=...)`). This is the seam for approval gates
and policy review.
