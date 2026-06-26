"""Orchestrator: the single entry point the API calls.

Owns the compiled graph (built once, reused across requests), runs workflows
with per-session checkpoint threads, records execution history, and exposes both
buffered and streaming execution. This is the boundary between transport (HTTP)
and the agent runtime.
"""

from __future__ import annotations

import time
import uuid
from collections.abc import AsyncIterator
from typing import Any

from enterprise_multi_agent.config.settings import Settings, get_settings
from enterprise_multi_agent.graph.builder import build_deps, build_graph
from enterprise_multi_agent.graph.state import new_state
from enterprise_multi_agent.memory.session_store import (
    SessionStore,
    Turn,
    WorkflowRecord,
    get_session_store,
)
from enterprise_multi_agent.monitoring.logging import bind_context, get_logger
from enterprise_multi_agent.monitoring.metrics import WORKFLOW_LATENCY, WORKFLOW_RUNS

logger = get_logger(__name__)


class Orchestrator:
    def __init__(self, settings: Settings, store: SessionStore) -> None:
        self.settings = settings
        self.store = store
        self._deps = build_deps(settings)
        self._graph = build_graph(self._deps)

    @property
    def graph(self):
        return self._graph

    async def run(
        self, query: str, *, session_id: str | None = None, workflow_id: str | None = None
    ) -> WorkflowRecord:
        session_id = session_id or uuid.uuid4().hex
        workflow_id = workflow_id or uuid.uuid4().hex
        bind_context(workflow_id=workflow_id, session_id=session_id)
        logger.info("workflow_start", query=query[:120])

        record = WorkflowRecord(
            workflow_id=workflow_id, session_id=session_id, query=query, status="running"
        )
        await self.store.save_workflow(record)
        await self.store.append_turn(session_id, Turn(role="user", content=query))

        state = new_state(query, session_id=session_id, workflow_id=workflow_id)
        config = {"configurable": {"thread_id": session_id}}
        start = time.perf_counter()
        try:
            with WORKFLOW_LATENCY.time():
                final: dict[str, Any] = await self._graph.ainvoke(state, config=config)
            record.status = final.get("status", "completed")
            record.answer = final.get("answer", "")
            record.trace = final.get("trace", [])
            record.metadata = {
                "plan": final.get("plan"),
                "sources": final.get("sources", []),
                "revision_count": final.get("revision_count", 0),
                "research_count": len(final.get("research", [])),
                "duration_ms": round((time.perf_counter() - start) * 1000, 1),
            }
            WORKFLOW_RUNS.labels(record.status).inc()
        except Exception as exc:  # noqa: BLE001 - top-level boundary
            logger.error("workflow_failed", error=str(exc))
            record.status = "error"
            record.answer = f"Workflow failed: {exc}"
            WORKFLOW_RUNS.labels("error").inc()

        await self.store.save_workflow(record)
        if record.answer:
            await self.store.append_turn(
                session_id, Turn(role="assistant", content=record.answer)
            )
        logger.info("workflow_end", status=record.status)
        return record

    async def stream(
        self, query: str, *, session_id: str | None = None
    ) -> AsyncIterator[dict[str, Any]]:
        """Yield per-node state updates as the graph executes (for SSE)."""
        session_id = session_id or uuid.uuid4().hex
        workflow_id = uuid.uuid4().hex
        state = new_state(query, session_id=session_id, workflow_id=workflow_id)
        config = {"configurable": {"thread_id": session_id}}
        await self.store.append_turn(session_id, Turn(role="user", content=query))
        final_answer = ""
        async for event in self._graph.astream(state, config=config):
            for node_name, update in event.items():
                if update and update.get("answer"):
                    final_answer = update["answer"]
                yield {"node": node_name, "update": _safe(update)}
        if final_answer:
            await self.store.append_turn(
                session_id, Turn(role="assistant", content=final_answer)
            )

    def agents_info(self) -> list[dict[str, str]]:
        return [
            {"name": "planner", "role": "Decompose intent into an execution plan"},
            {"name": "researcher", "role": "Gather and summarize information per step"},
            {"name": "synthesizer", "role": "Combine findings into the final cited answer"},
            {"name": "critic", "role": "Review the draft and drive revisions"},
        ]


def _safe(update: dict[str, Any] | None) -> dict[str, Any]:
    """Trim large/streamed fields for transport."""
    if not update:
        return {}
    out = dict(update)
    if "draft" in out:
        out["draft"] = out["draft"][:280]
    if "answer" in out:
        out["answer"] = out["answer"][:280]
    return out


_ORCH: Orchestrator | None = None


def get_orchestrator() -> Orchestrator:
    """Process-wide orchestrator singleton (FastAPI dependency)."""
    global _ORCH
    if _ORCH is None:
        _ORCH = Orchestrator(get_settings(), get_session_store())
    return _ORCH
