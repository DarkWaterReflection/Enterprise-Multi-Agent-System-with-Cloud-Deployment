# Agent Design

Every agent extends `agents/base.py::BaseAgent`, which provides the shared
plumbing: prompt assembly, a single **timed and metered** LLM call
(`_invoke`), an `AGENT_ROLE:` directive (so the offline mock returns
role-appropriate output), and uniform `AgentResult` traces.

Each agent does exactly one thing, validates the LLM's JSON against a Pydantic
schema (`agents/schemas.py`), and falls back deterministically on malformed
output — so a bad model response degrades quality rather than breaking the run.

## Mandatory agents

### Planner — `agents/planner/planner.py`
- **Responsibility:** understand intent; decompose into an ordered plan; assign
  each step to a downstream agent; handle retries/fallback planning.
- **Input:** `query: str` (+ optional context).
- **Output:** `Plan { goal, rationale, steps[] }` (capped at `max_plan_steps`).
- **Fallback:** a deterministic 2-step plan (research → synthesize) if the model
  output is unparseable or has no research step.
- **Success:** non-empty plan with ≥1 research step and exactly one synthesizer
  step.

### Research — `agents/researcher/researcher.py`
- **Responsibility:** gather information for one plan step; optionally augment
  with retrieved context (RAG) and tool output; summarize; assess source quality.
- **Input:** `PlanStep`, `query`, optional `retrieved_context`.
- **Output:** `ResearchResult { step_id, summary, findings[], sources[] }`.
- **Success:** ≥1 finding; sources carry a reliability label.

### Synthesizer — `agents/synthesizer/synthesizer.py`
- **Responsibility:** combine all research into one answer; de-duplicate; reconcile
  conflicts; produce numbered citations; address critic feedback on revision.
- **Input:** `query`, `list[ResearchResult]`, optional `feedback`.
- **Output:** final Markdown answer + de-duplicated `Source[]`.
- **Success:** coherent answer with a Sources section; no duplicate sources.

## Optional advanced agents

### Critic — `agents/critic.py` (implemented, wired)
- **Responsibility:** review the draft for factual support, completeness,
  contradictions, citation quality; approve or request revision.
- **Input:** `query`, `draft`, `findings`.
- **Output:** `Critique { approved, score, issues[], suggestions[] }`.
- **Drives:** the bounded revision loop (`max_agent_retries`). On critic failure,
  the draft is accepted rather than blocking the run.

### Scaffolded extension points
Add these as new `BaseAgent` subclasses + nodes; the graph builder is the single
wiring point:
- **Fact-Checker** — verify atomic claims against sources (mock role already
  supported: `AGENT_ROLE: factchecker`).
- **Memory Agent** — summarize/recall long-term context via the `SessionStore`.
- **Tool-Selection Agent** — choose tools from the `ToolRegistry` per step.
- **Risk Assessment / Report Generation / Evaluation** — policy gating, formatted
  deliverables, and LLM-as-judge scoring respectively.

## Adding an agent (recipe)

1. Define its output schema in `agents/schemas.py`.
2. Subclass `BaseAgent`; set `name`/`role`; write the system prompt; implement
   one public method that calls `self._invoke(...)` and validates the result.
3. Add a mock branch in `llm/providers/mock_provider.py` for offline tests.
4. Add a node method in `graph/nodes.py` and wire it in `graph/builder.py`.
5. Add unit tests in `tests/unit/test_agents.py`.
