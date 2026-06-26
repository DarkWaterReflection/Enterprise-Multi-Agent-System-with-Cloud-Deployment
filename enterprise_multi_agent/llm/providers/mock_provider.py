"""Deterministic offline provider.

The mock provider lets the entire multi-agent workflow — and the full test
suite — run with zero external dependencies or API keys. It inspects the
``AGENT_ROLE:`` directive that every agent embeds in its system prompt and
returns role-appropriate, schema-valid JSON (or prose for the synthesizer),
echoing the user query so output is observably tied to the input.

This is what makes the platform demoable in CI, in interviews, and on a laptop
with no network — while remaining behind the exact same :class:`BaseLLM`
interface as the real providers.
"""

from __future__ import annotations

import json
import re

from enterprise_multi_agent.llm.base import BaseLLM, LLMResponse, Message

_ROLE_RE = re.compile(r"AGENT_ROLE:\s*(\w+)", re.IGNORECASE)


def _detect_role(system: str | None, messages: list[Message]) -> str:
    haystack = (system or "") + " " + " ".join(m.content for m in messages)
    match = _ROLE_RE.search(haystack)
    return match.group(1).lower() if match else "assistant"


def _last_user_text(messages: list[Message]) -> str:
    for m in reversed(messages):
        if m.role.value == "user":
            return m.content.strip()
    return messages[-1].content.strip() if messages else ""


class MockLLM(BaseLLM):
    provider_name = "mock"

    async def _complete(
        self,
        messages: list[Message],
        *,
        system: str | None,
        temperature: float,
        max_tokens: int,
        json_mode: bool,
    ) -> LLMResponse:
        role = _detect_role(system, messages)
        query = _last_user_text(messages)
        text = self._payload_for(role, query, json_mode)
        prompt_tokens = sum(len(m.content.split()) for m in messages) + len((system or "").split())
        return LLMResponse(
            text=text,
            provider=self.provider_name,
            model=self.model,
            prompt_tokens=prompt_tokens,
            completion_tokens=len(text.split()),
            finish_reason="stop",
            raw={"mock": True, "role": role},
        )

    @staticmethod
    def _payload_for(role: str, query: str, json_mode: bool) -> str:
        snippet = (query[:140] + "…") if len(query) > 140 else query
        if role == "planner":
            return json.dumps(
                {
                    "goal": snippet,
                    "rationale": "Decomposed the request into research-then-synthesize steps.",
                    "steps": [
                        {
                            "id": 1,
                            "description": f"Research background and key facts for: {snippet}",
                            "agent": "researcher",
                        },
                        {
                            "id": 2,
                            "description": f"Research edge cases for: {snippet}",
                            "agent": "researcher",
                        },
                        {
                            "id": 3,
                            "description": "Synthesize findings into a cited final answer.",
                            "agent": "synthesizer",
                        },
                    ],
                }
            )
        if role == "researcher":
            return json.dumps(
                {
                    "summary": f"Key findings relevant to '{snippet}'.",
                    "findings": [
                        f"Finding A about {snippet}.",
                        f"Finding B providing supporting context for {snippet}.",
                    ],
                    "sources": [
                        {
                            "title": "Reference Source 1",
                            "url": "https://example.com/source-1",
                            "reliability": "high",
                        }
                    ],
                }
            )
        if role == "critic":
            return json.dumps(
                {"approved": True, "score": 0.92, "issues": [], "suggestions": []}
            )
        if role == "factchecker":
            return json.dumps(
                {"verdict": "supported", "confidence": 0.9, "unsupported_claims": []}
            )
        # synthesizer / assistant → prose
        return (
            f"## Answer\n\nBased on the gathered research, here is a synthesized response "
            f"to: **{snippet}**\n\n"
            "- Point one consolidated from the research findings.\n"
            "- Point two reconciling the sources.\n\n"
            "**Sources:** [1] https://example.com/source-1"
        )
