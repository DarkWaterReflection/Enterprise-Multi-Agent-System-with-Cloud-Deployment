"""Graph nodes.

Each node is an async callable ``(state) -> partial_state``. Nodes adapt the
pure agents into the LangGraph state machine, append a trace entry, and contain
their own error handling so a single failure degrades gracefully (status flips
to ``error`` and the run still terminates with whatever was produced).
"""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass

from enterprise_multi_agent.agents.critic import CriticAgent
from enterprise_multi_agent.agents.planner.planner import PlannerAgent
from enterprise_multi_agent.agents.researcher.researcher import ResearchAgent
from enterprise_multi_agent.agents.schemas import Plan, ResearchResult
from enterprise_multi_agent.agents.synthesizer.synthesizer import SynthesizerAgent
from enterprise_multi_agent.config.settings import Settings
from enterprise_multi_agent.graph.state import WorkflowState
from enterprise_multi_agent.monitoring.logging import get_logger
from enterprise_multi_agent.retrieval.vector_store import VectorStore

logger = get_logger(__name__)


@dataclass(slots=True)
class GraphDeps:
    """Everything the nodes need, injected at graph-build time (testable)."""

    planner: PlannerAgent
    researcher: ResearchAgent
    synthesizer: SynthesizerAgent
    critic: CriticAgent
    settings: Settings
    vector_store: VectorStore | None = None


class Nodes:
    def __init__(self, deps: GraphDeps) -> None:
        self.d = deps

    # --- planning -----------------------------------------------------------
    async def plan(self, state: WorkflowState) -> dict:
        try:
            plan, result = await self.d.planner.plan(state["query"])
            return {"plan": plan.model_dump(), "trace": [result.to_trace()]}
        except Exception as exc:  # noqa: BLE001 - boundary node
            logger.error("plan_node_error", error=str(exc))
            return {"status": "error", "error": f"planner: {exc}", "trace": []}

    # --- research (parallel where beneficial) -------------------------------
    async def research(self, state: WorkflowState) -> dict:
        plan = Plan.model_validate(state["plan"])
        steps = plan.research_steps or plan.steps[:1]
        query = state["query"]

        async def run_step(step) -> tuple[ResearchResult, dict]:
            ctx = await self._retrieve(step.description)
            res, result = await self.d.researcher.research(
                step, query=query, retrieved_context=ctx
            )
            return res, result.to_trace()

        try:
            if self.d.settings.enable_parallel_research and len(steps) > 1:
                outcomes = await asyncio.gather(*(run_step(s) for s in steps))
            else:
                outcomes = [await run_step(s) for s in steps]
        except Exception as exc:  # noqa: BLE001
            logger.error("research_node_error", error=str(exc))
            return {"status": "error", "error": f"researcher: {exc}"}

        research = [r.model_dump() for r, _ in outcomes]
        traces = [t for _, t in outcomes]
        return {"research": research, "trace": traces}

    async def _retrieve(self, text: str) -> str | None:
        if not (self.d.settings.retrieval_enabled and self.d.vector_store):
            return None
        docs = await self.d.vector_store.search(text, top_k=self.d.settings.retrieval_top_k)
        if not docs:
            return None
        return "\n".join(f"- {d.text}" for d in docs)

    # --- synthesis ----------------------------------------------------------
    async def synthesize(self, state: WorkflowState) -> dict:
        research = [ResearchResult.model_validate(r) for r in state.get("research", [])]
        critique = state.get("critique") or {}
        feedback = critique.get("suggestions") or None
        try:
            answer, result, sources = await self.d.synthesizer.synthesize(
                state["query"], research, feedback=feedback
            )
        except Exception as exc:  # noqa: BLE001
            logger.error("synthesize_node_error", error=str(exc))
            return {"status": "error", "error": f"synthesizer: {exc}"}
        return {
            "draft": answer,
            "sources": [s.model_dump() for s in sources],
            "trace": [result.to_trace()],
        }

    # --- critique (optional) ------------------------------------------------
    async def critic(self, state: WorkflowState) -> dict:
        research = [ResearchResult.model_validate(r) for r in state.get("research", [])]
        findings = [f for r in research for f in r.findings]
        try:
            critique, result = await self.d.critic.review(
                state["query"], state.get("draft", ""), findings
            )
        except Exception as exc:  # noqa: BLE001
            logger.error("critic_node_error", error=str(exc))
            # On critic failure, accept the draft rather than blocking the run.
            return {"critique": {"approved": True, "score": 0.0}, "trace": []}
        return {
            "critique": critique.model_dump(),
            "revision_count": state.get("revision_count", 0) + (0 if critique.approved else 1),
            "trace": [result.to_trace()],
        }

    # --- finalize -----------------------------------------------------------
    async def finalize(self, state: WorkflowState) -> dict:
        status = "error" if state.get("status") == "error" else "completed"
        elapsed = (time.time() - state.get("started_at", time.time())) * 1000
        return {
            "answer": state.get("draft", "") or state.get("error", "No answer produced."),
            "status": status,
            "trace": [{"agent": "finalize", "latency_ms": round(elapsed, 1), "status": status}],
        }
