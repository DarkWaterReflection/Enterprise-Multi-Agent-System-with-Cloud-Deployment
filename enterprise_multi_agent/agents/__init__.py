"""Specialized collaborating agents.

Each agent is a thin, testable unit: a system prompt, a typed input, a single
LLM call, and a validated typed output. Agents know nothing about LangGraph —
the :mod:`enterprise_multi_agent.graph` package adapts them into graph nodes.
"""

from enterprise_multi_agent.agents.base import AgentResult, BaseAgent
from enterprise_multi_agent.agents.critic import CriticAgent
from enterprise_multi_agent.agents.planner.planner import PlannerAgent
from enterprise_multi_agent.agents.researcher.researcher import ResearchAgent
from enterprise_multi_agent.agents.synthesizer.synthesizer import SynthesizerAgent

__all__ = [
    "BaseAgent",
    "AgentResult",
    "PlannerAgent",
    "ResearchAgent",
    "SynthesizerAgent",
    "CriticAgent",
]
