"""Assemble and compile the LangGraph workflow.

Topology::

    START → plan → research → synthesize → [critic] ⇄ synthesize → finalize → END
                                              (revision loop, bounded)

Features wired here: conditional routing, a bounded revision loop, state
persistence via a checkpointer, optional human-in-the-loop interrupt before
synthesis, and Mermaid visualization.
"""

from __future__ import annotations

from typing import Any

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph

from enterprise_multi_agent.agents.critic import CriticAgent
from enterprise_multi_agent.agents.planner.planner import PlannerAgent
from enterprise_multi_agent.agents.researcher.researcher import ResearchAgent
from enterprise_multi_agent.agents.synthesizer.synthesizer import SynthesizerAgent
from enterprise_multi_agent.config.settings import Settings, get_settings
from enterprise_multi_agent.graph.nodes import GraphDeps, Nodes
from enterprise_multi_agent.graph.routing import (
    after_plan,
    after_research,
    make_after_critic,
    make_after_synthesize,
)
from enterprise_multi_agent.graph.state import WorkflowState
from enterprise_multi_agent.llm.base import BaseLLM
from enterprise_multi_agent.llm.factory import build_llm
from enterprise_multi_agent.retrieval.vector_store import VectorStore, build_vector_store


def build_deps(
    settings: Settings | None = None,
    *,
    llm: BaseLLM | None = None,
    vector_store: VectorStore | None = None,
) -> GraphDeps:
    """Construct the agent bundle. Accepts injected LLM/store for tests."""
    settings = settings or get_settings()
    llm = llm or build_llm(settings)
    if vector_store is None and settings.retrieval_enabled:
        vector_store = build_vector_store(settings.retrieval_backend.value)
    return GraphDeps(
        planner=PlannerAgent(llm, max_steps=settings.max_plan_steps),
        researcher=ResearchAgent(llm),
        synthesizer=SynthesizerAgent(llm),
        critic=CriticAgent(llm),
        settings=settings,
        vector_store=vector_store,
    )


def build_graph(deps: GraphDeps, *, checkpointer: Any | None = None):
    """Build and compile the workflow graph for the given dependencies."""
    settings = deps.settings
    nodes = Nodes(deps)

    g: StateGraph = StateGraph(WorkflowState)
    g.add_node("plan", nodes.plan)
    g.add_node("research", nodes.research)
    g.add_node("synthesize", nodes.synthesize)
    g.add_node("critic", nodes.critic)
    g.add_node("finalize", nodes.finalize)

    g.add_edge(START, "plan")
    g.add_conditional_edges("plan", after_plan, {"research": "research", "finalize": "finalize"})
    g.add_conditional_edges(
        "research", after_research, {"synthesize": "synthesize", "finalize": "finalize"}
    )
    g.add_conditional_edges(
        "synthesize",
        make_after_synthesize(settings),
        {"critic": "critic", "finalize": "finalize"},
    )
    g.add_conditional_edges(
        "critic",
        make_after_critic(settings),
        {"synthesize": "synthesize", "finalize": "finalize"},
    )
    g.add_edge("finalize", END)

    compile_kwargs: dict[str, Any] = {"checkpointer": checkpointer or MemorySaver()}
    if settings.hitl_enabled:
        # Pause before synthesis so a human can inspect/approve research.
        compile_kwargs["interrupt_before"] = ["synthesize"]
    return g.compile(**compile_kwargs)


def render_mermaid(compiled: Any) -> str:
    """Return a Mermaid diagram of the compiled graph (best-effort)."""
    try:
        return compiled.get_graph().draw_mermaid()
    except Exception:  # pragma: no cover - visualization is non-critical
        return (
            "graph TD\n"
            "    START --> plan\n"
            "    plan -->|ok| research\n"
            "    plan -->|error| finalize\n"
            "    research --> synthesize\n"
            "    synthesize --> critic\n"
            "    critic -->|approved| finalize\n"
            "    critic -->|revise| synthesize\n"
            "    finalize --> END"
        )
