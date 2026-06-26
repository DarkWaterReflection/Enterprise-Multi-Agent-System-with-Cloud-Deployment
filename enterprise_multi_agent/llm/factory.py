"""LLM construction + cross-cutting instrumentation.

:func:`build_llm` reads settings, constructs the configured provider, and wraps
it in :class:`InstrumentedLLM`, which adds retries (tenacity, exponential
backoff), Prometheus token/call metrics, and a uniform :class:`LLMError`. The
rest of the codebase only ever sees a :class:`BaseLLM`.
"""

from __future__ import annotations

from collections.abc import AsyncIterator

from tenacity import (
    AsyncRetrying,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from enterprise_multi_agent.config.settings import LLMProvider, Settings, get_settings
from enterprise_multi_agent.llm.base import BaseLLM, LLMError, LLMResponse, Message
from enterprise_multi_agent.monitoring.logging import get_logger
from enterprise_multi_agent.monitoring.metrics import LLM_CALLS, LLM_TOKENS

logger = get_logger(__name__)


class InstrumentedLLM(BaseLLM):
    """Decorator adding retries + metrics around any concrete provider."""

    def __init__(self, inner: BaseLLM, *, max_retries: int) -> None:
        super().__init__(inner.model, temperature=inner.temperature, max_tokens=inner.max_tokens)
        self._inner = inner
        self.provider_name = inner.provider_name
        self._max_retries = max(1, max_retries)

    async def generate(self, messages: list[Message], **kwargs) -> LLMResponse:
        retryer = AsyncRetrying(
            stop=stop_after_attempt(self._max_retries),
            wait=wait_exponential(multiplier=0.5, min=0.5, max=8),
            retry=retry_if_exception_type((LLMError, ConnectionError, TimeoutError)),
            reraise=True,
        )
        try:
            async for attempt in retryer:
                with attempt:
                    resp = await self._inner.generate(messages, **kwargs)
        except Exception as exc:
            LLM_CALLS.labels(self.provider_name, self.model, "error").inc()
            logger.error("llm_call_failed", provider=self.provider_name, error=str(exc))
            raise LLMError(str(exc)) from exc

        LLM_CALLS.labels(self.provider_name, self.model, "ok").inc()
        LLM_TOKENS.labels(self.provider_name, self.model, "prompt").inc(resp.prompt_tokens)
        LLM_TOKENS.labels(self.provider_name, self.model, "completion").inc(resp.completion_tokens)
        return resp

    async def stream(self, messages: list[Message], **kwargs) -> AsyncIterator[str]:
        async for chunk in self._inner.stream(messages, **kwargs):
            yield chunk


def _construct(settings: Settings) -> BaseLLM:
    p = settings.llm_provider
    common = {"temperature": settings.llm_temperature, "max_tokens": settings.llm_max_tokens}

    if p == LLMProvider.MOCK:
        from enterprise_multi_agent.llm.providers.mock_provider import MockLLM

        return MockLLM(settings.llm_model, **common)

    if p == LLMProvider.ANTHROPIC:
        from enterprise_multi_agent.llm.providers.anthropic_provider import AnthropicLLM

        return AnthropicLLM(
            settings.llm_model,
            api_key=settings.anthropic_api_key,
            timeout=settings.llm_timeout_seconds,
            **common,
        )

    if p == LLMProvider.OPENAI:
        from enterprise_multi_agent.llm.providers.openai_provider import OpenAICompatibleLLM

        return OpenAICompatibleLLM(
            settings.llm_model,
            provider_name="openai",
            api_key=settings.openai_api_key,
            timeout=settings.llm_timeout_seconds,
            **common,
        )

    if p == LLMProvider.OLLAMA:
        from enterprise_multi_agent.llm.providers.openai_provider import OpenAICompatibleLLM

        return OpenAICompatibleLLM(
            settings.llm_model,
            provider_name="ollama",
            base_url=settings.ollama_base_url,
            timeout=settings.llm_timeout_seconds,
            **common,
        )

    if p == LLMProvider.OPENROUTER:
        from enterprise_multi_agent.llm.providers.openai_provider import OpenAICompatibleLLM

        return OpenAICompatibleLLM(
            settings.llm_model,
            provider_name="openrouter",
            api_key=settings.openrouter_api_key,
            base_url=settings.openrouter_base_url,
            timeout=settings.llm_timeout_seconds,
            default_headers={"X-Title": settings.app_name},
            **common,
        )

    if p == LLMProvider.AZURE_OPENAI:
        from enterprise_multi_agent.llm.providers.openai_provider import AzureOpenAILLM

        return AzureOpenAILLM(
            settings.azure_openai_deployment or settings.llm_model,
            api_key=settings.azure_openai_api_key,
            endpoint=settings.azure_openai_endpoint,
            api_version=settings.azure_openai_api_version,
            timeout=settings.llm_timeout_seconds,
            **common,
        )

    if p == LLMProvider.GEMINI:
        from enterprise_multi_agent.llm.providers.gemini_provider import GeminiLLM

        return GeminiLLM(settings.llm_model, api_key=settings.google_api_key, **common)

    raise LLMError(f"Unsupported provider: {p}")


def build_llm(settings: Settings | None = None) -> BaseLLM:
    """Build the configured, instrumented LLM client."""
    settings = settings or get_settings()
    inner = _construct(settings)
    logger.info("llm_initialized", provider=inner.provider_name, model=inner.model)
    return InstrumentedLLM(inner, max_retries=settings.llm_max_retries)
