"""Provider-agnostic LLM interface and shared value objects."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class Role(str, Enum):
    SYSTEM = "system"
    USER = "user"
    ASSISTANT = "assistant"


@dataclass(slots=True)
class Message:
    role: Role
    content: str

    def as_dict(self) -> dict[str, str]:
        return {"role": self.role.value, "content": self.content}


@dataclass(slots=True)
class LLMResponse:
    """Normalized response returned by every provider."""

    text: str
    provider: str
    model: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    finish_reason: str | None = None
    raw: dict[str, Any] = field(default_factory=dict)

    @property
    def total_tokens(self) -> int:
        return self.prompt_tokens + self.completion_tokens

    def json(self) -> Any:
        """Parse the response text as JSON, tolerating ```json fenced blocks."""
        text = self.text.strip()
        if text.startswith("```"):
            text = text.split("```", 2)[1]
            if text.startswith("json"):
                text = text[4:]
            text = text.strip()
        return json.loads(text)


class LLMError(RuntimeError):
    """Raised when a provider call fails after exhausting retries."""


class BaseLLM:
    """Abstract async chat-completion interface.

    Concrete subclasses implement :meth:`_complete` (and optionally
    :meth:`_stream`). The public :meth:`generate` wraps calls with metrics and a
    uniform error type; retry policy lives in the factory-wired decorator.
    """

    provider_name: str = "base"

    def __init__(self, model: str, *, temperature: float = 0.2, max_tokens: int = 2048) -> None:
        self.model = model
        self.temperature = temperature
        self.max_tokens = max_tokens

    async def generate(
        self,
        messages: list[Message],
        *,
        system: str | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
        json_mode: bool = False,
    ) -> LLMResponse:
        """Run a single chat completion and return a normalized response."""
        return await self._complete(
            messages,
            system=system,
            temperature=self.temperature if temperature is None else temperature,
            max_tokens=self.max_tokens if max_tokens is None else max_tokens,
            json_mode=json_mode,
        )

    async def stream(
        self,
        messages: list[Message],
        *,
        system: str | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> AsyncIterator[str]:
        """Yield text chunks. Default: emit the full completion as one chunk."""
        resp = await self.generate(
            messages, system=system, temperature=temperature, max_tokens=max_tokens
        )
        yield resp.text

    # --- to be implemented by concrete providers ----------------------------
    async def _complete(
        self,
        messages: list[Message],
        *,
        system: str | None,
        temperature: float,
        max_tokens: int,
        json_mode: bool,
    ) -> LLMResponse:
        raise NotImplementedError
