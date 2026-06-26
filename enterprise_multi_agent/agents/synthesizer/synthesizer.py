"""Synthesizer Agent.

Combines all research outputs into a single coherent answer: de-duplicates
overlapping findings, reconciles conflicts, and appends numbered citations
derived from the collected sources.
"""

from __future__ import annotations

from enterprise_multi_agent.agents.base import AgentResult, BaseAgent
from enterprise_multi_agent.agents.schemas import ResearchResult, Source

_SYSTEM = """AGENT_ROLE: synthesizer
You are the Synthesizer Agent in an enterprise multi-agent system.
You are given the user's request and the structured findings from one or more
research passes. Produce the FINAL answer:
- Integrate the findings into a clear, well-structured response (Markdown).
- Remove duplication and explicitly reconcile any conflicting findings.
- Be precise and do not invent facts beyond the provided findings.
- End with a "Sources" section listing the provided sources as a numbered list,
  and cite them inline as [n] where relevant.
If revision feedback is provided, address every point."""


class SynthesizerAgent(BaseAgent):
    name = "synthesizer"
    role = "synthesizer"

    async def synthesize(
        self,
        query: str,
        research: list[ResearchResult],
        *,
        feedback: list[str] | None = None,
    ) -> tuple[str, AgentResult, list[Source]]:
        sources = self._dedupe_sources(research)
        blocks: list[str] = [f"User request:\n{query}\n", "Research findings:"]
        for r in research:
            blocks.append(f"\n[step {r.step_id}] {r.summary}")
            for f in r.findings:
                blocks.append(f"  - {f}")
        if sources:
            blocks.append("\nAvailable sources:")
            for i, s in enumerate(sources, 1):
                blocks.append(f"  [{i}] {s.title} {s.url}".rstrip())
        if feedback:
            blocks.append("\nRevision feedback to address:")
            blocks.extend(f"  - {fb}" for fb in feedback)

        resp, result = await self._invoke("\n".join(blocks), json_mode=False)
        answer = resp.text.strip()
        result.output = {"answer_preview": answer[:280], "source_count": len(sources)}
        return answer, result, sources

    @staticmethod
    def _dedupe_sources(research: list[ResearchResult]) -> list[Source]:
        seen: set[str] = set()
        unique: list[Source] = []
        for r in research:
            for s in r.sources:
                key = (s.url or s.title).strip().lower()
                if key and key not in seen:
                    seen.add(key)
                    unique.append(s)
        return unique
