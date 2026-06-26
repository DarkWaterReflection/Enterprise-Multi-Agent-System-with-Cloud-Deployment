"""Base agent: shared LLM plumbing, tracing, and metrics."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

from enterprise_multi_agent.llm.base import BaseLLM, LLMResponse, Message, Role
from enterprise_multi_agent.monitoring.logging import get_logger
from enterprise_multi_agent.monitoring.metrics import AGENT_ERRORS, AGENT_LATENCY

logger = get_logger(__name__)


@dataclass(slots=True)
class AgentResult:
    """Uniform, serializable record of one agent invocation (for traces)."""

    agent: str
    output: Any
    latency_ms: float
    prompt_tokens: int = 0
    completion_tokens: int = 0
    model: str = ""
    error: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_trace(self) -> dict[str, Any]:
        return {
            "agent": self.agent,
            "latency_ms": round(self.latency_ms, 2),
            "tokens": {"prompt": self.prompt_tokens, "completion": self.completion_tokens},
            "model": self.model,
            "error": self.error,
            "metadata": self.metadata,
        }


class BaseAgent:
    """Common behaviour: prompt assembly, a timed/metered LLM call, role tagging.

    Subclasses set :attr:`name` and :attr:`role` and implement a public method
    that calls :meth:`_invoke`. The ``role`` is embedded as an ``AGENT_ROLE:``
    directive so the offline mock provider can emit role-appropriate output.
    """

    name: str = "agent"
    role: str = "assistant"

    def __init__(self, llm: BaseLLM) -> None:
        self.llm = llm

    @property
    def system_prompt(self) -> str:  # pragma: no cover - overridden
        return f"AGENT_ROLE: {self.role}\nYou are a helpful agent."

    async def _invoke(
        self,
        user_content: str,
        *,
        json_mode: bool = False,
        history: list[Message] | None = None,
    ) -> tuple[LLMResponse, AgentResult]:
        messages = list(history or [])
        messages.append(Message(role=Role.USER, content=user_content))
        start = time.perf_counter()
        try:
            with AGENT_LATENCY.labels(self.name).time():
                resp = await self.llm.generate(
                    messages, system=self.system_prompt, json_mode=json_mode
                )
        except Exception as exc:
            AGENT_ERRORS.labels(self.name, type(exc).__name__).inc()
            logger.error("agent_failed", agent=self.name, error=str(exc))
            raise
        latency_ms = (time.perf_counter() - start) * 1000
        result = AgentResult(
            agent=self.name,
            output=None,
            latency_ms=latency_ms,
            prompt_tokens=resp.prompt_tokens,
            completion_tokens=resp.completion_tokens,
            model=resp.model,
        )
        logger.info(
            "agent_completed",
            agent=self.name,
            latency_ms=round(latency_ms, 1),
            tokens=resp.total_tokens,
        )
        return resp, result
