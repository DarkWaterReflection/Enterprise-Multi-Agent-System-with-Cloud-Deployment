"""OpenAI-compatible provider.

A single implementation covers OpenAI, Azure OpenAI, Ollama, and OpenRouter —
they all speak the OpenAI Chat Completions wire format. The differences
(base URL, auth, deployment routing) are isolated to construction, keeping the
completion path identical across all four.
"""

from __future__ import annotations

from collections.abc import AsyncIterator

from enterprise_multi_agent.llm.base import BaseLLM, LLMError, LLMResponse, Message


class OpenAICompatibleLLM(BaseLLM):
    """Works with OpenAI, Ollama and OpenRouter via ``base_url`` overrides."""

    def __init__(
        self,
        model: str,
        *,
        provider_name: str = "openai",
        api_key: str = "",
        base_url: str | None = None,
        temperature: float = 0.2,
        max_tokens: int = 2048,
        timeout: int = 60,
        default_headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(model, temperature=temperature, max_tokens=max_tokens)
        self.provider_name = provider_name
        try:
            from openai import AsyncOpenAI
        except ImportError as exc:  # pragma: no cover
            raise LLMError(
                "openai SDK not installed. Run: pip install 'enterprise-multi-agent[openai]'"
            ) from exc
        self._client = AsyncOpenAI(
            api_key=api_key or "not-needed",
            base_url=base_url,
            timeout=timeout,
            default_headers=default_headers,
        )

    @staticmethod
    def _to_payload(messages: list[Message], system: str | None) -> list[dict[str, str]]:
        payload = [m.as_dict() for m in messages]
        if system:
            payload.insert(0, {"role": "system", "content": system})
        return payload

    async def _complete(
        self,
        messages: list[Message],
        *,
        system: str | None,
        temperature: float,
        max_tokens: int,
        json_mode: bool,
    ) -> LLMResponse:
        kwargs: dict = {}
        if json_mode:
            kwargs["response_format"] = {"type": "json_object"}
        resp = await self._client.chat.completions.create(
            model=self.model,
            messages=self._to_payload(messages, system),
            temperature=temperature,
            max_tokens=max_tokens,
            **kwargs,
        )
        choice = resp.choices[0]
        usage = resp.usage
        return LLMResponse(
            text=choice.message.content or "",
            provider=self.provider_name,
            model=self.model,
            prompt_tokens=getattr(usage, "prompt_tokens", 0) if usage else 0,
            completion_tokens=getattr(usage, "completion_tokens", 0) if usage else 0,
            finish_reason=choice.finish_reason,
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
        stream = await self._client.chat.completions.create(
            model=self.model,
            messages=self._to_payload(messages, system),
            temperature=self.temperature if temperature is None else temperature,
            max_tokens=self.max_tokens if max_tokens is None else max_tokens,
            stream=True,
        )
        async for chunk in stream:
            delta = chunk.choices[0].delta.content
            if delta:
                yield delta


class AzureOpenAILLM(OpenAICompatibleLLM):
    """Azure OpenAI uses a deployment name as the model and a distinct client."""

    def __init__(
        self,
        deployment: str,
        *,
        api_key: str,
        endpoint: str,
        api_version: str = "2024-06-01",
        temperature: float = 0.2,
        max_tokens: int = 2048,
        timeout: int = 60,
    ) -> None:
        # Bypass parent client construction; build the Azure client instead.
        BaseLLM.__init__(self, deployment, temperature=temperature, max_tokens=max_tokens)
        self.provider_name = "azure_openai"
        try:
            from openai import AsyncAzureOpenAI
        except ImportError as exc:  # pragma: no cover
            raise LLMError("openai SDK not installed for Azure provider.") from exc
        if not (api_key and endpoint):
            raise LLMError("AZURE_OPENAI_API_KEY and AZURE_OPENAI_ENDPOINT are required.")
        self._client = AsyncAzureOpenAI(
            api_key=api_key,
            azure_endpoint=endpoint,
            api_version=api_version,
            timeout=timeout,
        )
