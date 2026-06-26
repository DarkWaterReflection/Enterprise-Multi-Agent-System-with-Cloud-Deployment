"""Critic Agent (optional, advanced).

Reviews the synthesized draft for accuracy, completeness, and unsupported
claims. Drives the workflow's revision loop: if not approved, the synthesizer
runs again with the critic's feedback (bounded by a retry budget).
"""

from __future__ import annotations

from pydantic import ValidationError

from enterprise_multi_agent.agents.base import AgentResult, BaseAgent
from enterprise_multi_agent.agents.schemas import Critique
from enterprise_multi_agent.monitoring.logging import get_logger

logger = get_logger(__name__)

_SYSTEM = """AGENT_ROLE: critic
You are the Critic Agent in an enterprise multi-agent system.
Evaluate the draft answer against the user's request and the research findings.
Check for: factual support, unsupported claims, missing aspects, internal
contradictions, and citation quality.

Return ONLY valid JSON:
{
  "approved": true|false,
  "score": 0.0-1.0,
  "issues": ["<problem>", "..."],
  "suggestions": ["<concrete fix>", "..."]
}
Approve (approved=true) only if the draft is accurate and adequately addresses
the request."""


class CriticAgent(BaseAgent):
    name = "critic"
    role = "critic"

    @property
    def system_prompt(self) -> str:
        return _SYSTEM

    async def review(
        self, query: str, draft: str, findings: list[str]
    ) -> tuple[Critique, AgentResult]:
        user = (
            f"User request:\n{query}\n\n"
            f"Research findings:\n- " + "\n- ".join(findings[:20]) + "\n\n"
            f"Draft answer:\n{draft}"
        )
        resp, result = await self._invoke(user, json_mode=True)
        try:
            critique = Critique.model_validate(resp.json())
        except (ValidationError, ValueError) as exc:
            logger.warning("critic_parse_failed", error=str(exc))
            critique = Critique(approved=True, score=0.5, issues=["critic_unparseable"])
            result.metadata["fallback"] = "parse_error"
        result.output = critique.model_dump()
        return critique, result
