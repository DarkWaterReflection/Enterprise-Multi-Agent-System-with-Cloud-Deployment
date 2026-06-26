"""Conditional routing functions for the workflow graph.

These pure functions inspect the state and return the name of the next node,
implementing error short-circuits and the critic-driven revision loop (bounded
by ``max_agent_retries``).
"""

from __future__ import annotations

from enterprise_multi_agent.config.settings import Settings
from enterprise_multi_agent.graph.state import WorkflowState


def after_plan(state: WorkflowState) -> str:
    """Skip straight to finalize if planning failed."""
    return "finalize" if state.get("status") == "error" else "research"


def after_research(state: WorkflowState) -> str:
    return "finalize" if state.get("status") == "error" else "synthesize"


def make_after_synthesize(settings: Settings):
    def after_synthesize(state: WorkflowState) -> str:
        if state.get("status") == "error":
            return "finalize"
        return "critic" if settings.enable_critic else "finalize"

    return after_synthesize


def make_after_critic(settings: Settings):
    def after_critic(state: WorkflowState) -> str:
        critique = state.get("critique") or {}
        approved = critique.get("approved", True)
        revisions = state.get("revision_count", 0)
        if approved or revisions >= settings.max_agent_retries:
            return "finalize"
        return "synthesize"  # revision loop

    return after_critic
