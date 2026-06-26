"""Research Agent.

Gathers information for a single plan step. Optionally augments the prompt with
retrieved context (RAG) and/or tool output before asking the LLM to summarize
findings and assess source quality.
"""

from __future__ import annotations

from pydantic import ValidationError

from enterprise_multi_agent.agents.base import AgentResult, BaseAgent
from enterprise_multi_agent.agents.schemas import PlanStep, ResearchResult, Source
from enterprise_multi_agent.monitoring.logging import get_logger

logger = get_logger(__name__)

_SYSTEM = """AGENT_ROLE: researcher
You are the Research Agent in an enterprise multi-agent system.
Given a research task (and optional retrieved context), gather the relevant
facts, summarize them, and assess the reliability of each source.

Return ONLY valid JSON with this shape:
{
  "summary": "<2-3 sentence synthesis of what you found>",
  "findings": ["<atomic factual finding>", "..."],
  "sources": [{"title": "<source>", "url": "<url or ''>", "reliability": "high|medium|low"}]
}
Only cite sources you were given or that are well-established. If you are
uncertain, say so in a finding and mark reliability accordingly."""


class ResearchAgent(BaseAgent):
    name = "researcher"
    role = "researcher"

    async def research(
        self,
        step: PlanStep,
        *,
        query: str,
        retrieved_context: str | None = None,
    ) -> tuple[ResearchResult, AgentResult]:
        parts = [f"Overall goal: {query}", f"Research task: {step.description}"]
        if retrieved_context:
            parts.append(f"\nRetrieved context:\n{retrieved_context}")
        resp, result = await self._invoke("\n".join(parts), json_mode=True)
        try:
            research = ResearchResult.model_validate(resp.json())
        except (ValidationError, ValueError) as exc:
            logger.warning("researcher_parse_failed", step=step.id, error=str(exc))
            research = ResearchResult(
                summary=resp.text[:500],
                findings=[resp.text[:500]] if resp.text else [],
                sources=[Source(title="model-output", reliability="low")],
            )
            result.metadata["fallback"] = "parse_error"
        research.step_id = step.id
        result.output = research.model_dump()
        result.metadata["step_id"] = step.id
        return research, result
