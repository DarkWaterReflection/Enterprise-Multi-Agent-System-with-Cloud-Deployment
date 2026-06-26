"""LangGraph state schema.

``WorkflowState`` is the single shared object threaded through every node.
List fields use the ``operator.add`` reducer so concurrent / sequential nodes
*accumulate* into them (e.g. each node appends its own trace entry) instead of
overwriting — this is what makes the trace and research history complete.
"""

from __future__ import annotations

import operator
import time
import uuid
from typing import Annotated, Any, TypedDict


class WorkflowState(TypedDict, total=False):
    # --- inputs ---
    query: str
    session_id: str
    workflow_id: str

    # --- intermediate artifacts ---
    plan: dict[str, Any]
    research: Annotated[list[dict[str, Any]], operator.add]
    draft: str
    critique: dict[str, Any]
    sources: list[dict[str, Any]]
    revision_count: int

    # --- outputs ---
    answer: str
    status: str  # running | completed | error
    error: str | None

    # --- observability ---
    trace: Annotated[list[dict[str, Any]], operator.add]
    started_at: float


def new_state(query: str, *, session_id: str, workflow_id: str | None = None) -> WorkflowState:
    """Construct the initial state for a workflow run."""
    return WorkflowState(
        query=query,
        session_id=session_id,
        workflow_id=workflow_id or uuid.uuid4().hex,
        research=[],
        revision_count=0,
        status="running",
        error=None,
        trace=[],
        started_at=time.time(),
    )
