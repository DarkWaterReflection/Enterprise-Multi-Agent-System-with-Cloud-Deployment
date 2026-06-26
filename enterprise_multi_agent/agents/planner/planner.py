"""Planner Agent.

Understands user intent, decomposes the request into an ordered plan, and
assigns each step to a downstream agent. Fallback planning guarantees the
workflow always has at least one actionable research step even if the LLM
returns something unusable.
"""

from __future__ import annotations

from pydantic import ValidationError

from enterprise_multi_agent.agents.base import AgentResult, BaseAgent
from enterprise_multi_agent.agents.schemas import Plan, PlanStep
from enterprise_multi_agent.monitoring.logging import get_logger

logger = get_logger(__name__)

_SYSTEM = """AGENT_ROLE: planner
You are the Planner Agent in an enterprise multi-agent system.
Your job: understand the user's intent and decompose the request into a concise,
ordered execution plan. Assign each step to a downstream agent — use "researcher"
for information gathering and "synthesizer" for the final consolidation step.

Return ONLY valid JSON with this exact shape:
{
  "goal": "<one-sentence restatement of the user's goal>",
  "rationale": "<brief reasoning for the decomposition>",
  "steps": [
    {"id": 1, "description": "<actionable step>", "agent": "researcher"},
    {"id": 2, "description": "Synthesize findings into the final answer", "agent": "synthesizer"}
  ]
}
Keep the plan focused: at most {max_steps} steps. Always include exactly one final
synthesizer step."""


class PlannerAgent(BaseAgent):
    name = "planner"
    role = "planner"

    def __init__(self, llm, *, max_steps: int = 6) -> None:
        super().__init__(llm)
        self.max_steps = max_steps

    @property
    def system_prompt(self) -> str:
        return _SYSTEM.replace("{max_steps}", str(self.max_steps))

    async def plan(self, query: str, *, context: str | None = None) -> tuple[Plan, AgentResult]:
        user = query if not context else f"Context:\n{context}\n\nRequest:\n{query}"
        resp, result = await self._invoke(user, json_mode=True)
        try:
            plan = Plan.model_validate(resp.json())
            plan.steps = plan.steps[: self.max_steps]
            if not plan.research_steps:
                plan = self._fallback(query)
                result.metadata["fallback"] = "no_research_steps"
        except (ValidationError, ValueError) as exc:
            logger.warning("planner_parse_failed", error=str(exc))
            plan = self._fallback(query)
            result.metadata["fallback"] = "parse_error"
        result.output = plan.model_dump()
        return plan, result

    @staticmethod
    def _fallback(query: str) -> Plan:
        """Deterministic minimal plan used when the LLM output is unusable."""
        return Plan(
            goal=query,
            rationale="Fallback plan: single research pass then synthesis.",
            steps=[
                PlanStep(id=1, description=f"Research: {query}", agent="researcher"),
                PlanStep(id=2, description="Synthesize the final answer", agent="synthesizer"),
            ],
        )
