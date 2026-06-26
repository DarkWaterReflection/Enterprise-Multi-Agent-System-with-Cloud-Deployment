"""Anthropic Claude provider (default).

Uses the official async ``anthropic`` SDK. The SDK is imported lazily so the
package installs and runs (via the mock provider) without the optional
dependency present.
"""

from __future__ import annotations

from collections.abc import AsyncIterator

from enterprise_multi_agent.llm.base import BaseLLM, LLMError, LLMResponse, Message, Role


class AnthropicLLM(BaseLLM):
    provider_name = "anthropic"

    def __init__(
        self,
        model: str,
        *,
        api_key: str,
        temperature: float = 0.2,
        max_tokens: int = 2048,
        timeout: int = 60,
    ) -> None:
        super().__init__(model, temperature=temperature, max_tokens=max_tokens)
        try:
            from anthropic import AsyncAnthropic
        except ImportError as exc:  # pragma: no cover
            raise LLMError(
                "anthropic SDK not installed. Run: pip install 'enterprise-multi-agent[anthropic]'"
            ) from exc
        if not api_key:
            raise LLMError("ANTHROPIC_API_KEY is required for the anthropic provider.")
        self._client = AsyncAnthropic(api_key=api_key, timeout=timeout)

    @staticmethod
    def _split(messages: list[Message]) -> list[dict[str, str]]:
        # Anthropic takes the system prompt separately; only user/assistant turns here.
        return [m.as_dict() for m in messages if m.role != Role.SYSTEM]

    async def _complete(
        self,
        messages: list[Message],
        *,
        system: str | None,
        temperature: float,
        max_tokens: int,
        json_mode: bool,
    ) -> LLMResponse:
        sys_prompt = system or ""
        if json_mode:
            sys_prompt = (sys_prompt + "\n\nRespond with valid JSON only.").strip()
        resp = await self._client.messages.create(
            model=self.model,
            system=sys_prompt or None,
            messages=self._split(messages),
            temperature=temperature,
            max_tokens=max_tokens,
        )
        text = "".join(block.text for block in resp.content if block.type == "text")
        return LLMResponse(
            text=text,
            provider=self.provider_name,
            model=self.model,
            prompt_tokens=resp.usage.input_tokens,
            completion_tokens=resp.usage.output_tokens,
            finish_reason=resp.stop_reason,
            raw={"id": resp.id},
        )

    async def stream(
        self,
        messages: list[Message],
        *,
        system: str | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> AsyncIterator[str]:
        async with self._client.messages.stream(
            model=self.model,
            system=system or None,
            messages=self._split(messages),
            temperature=self.temperature if temperature is None else temperature,
            max_tokens=self.max_tokens if max_tokens is None else max_tokens,
        ) as stream:
            async for chunk in stream.text_stream:
                yield chunk
