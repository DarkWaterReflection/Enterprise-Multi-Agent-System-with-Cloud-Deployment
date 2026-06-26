"""Google Gemini provider via the ``google-generativeai`` SDK."""

from __future__ import annotations

from enterprise_multi_agent.llm.base import BaseLLM, LLMError, LLMResponse, Message, Role


class GeminiLLM(BaseLLM):
    provider_name = "gemini"

    def __init__(
        self,
        model: str,
        *,
        api_key: str,
        temperature: float = 0.2,
        max_tokens: int = 2048,
    ) -> None:
        super().__init__(model, temperature=temperature, max_tokens=max_tokens)
        try:
            import google.generativeai as genai
        except ImportError as exc:  # pragma: no cover
            raise LLMError(
                "google-generativeai not installed. "
                "Run: pip install 'enterprise-multi-agent[gemini]'"
            ) from exc
        if not api_key:
            raise LLMError("GOOGLE_API_KEY is required for the gemini provider.")
        genai.configure(api_key=api_key)
        self._genai = genai

    @staticmethod
    def _to_contents(messages: list[Message]) -> list[dict]:
        role_map = {Role.USER: "user", Role.ASSISTANT: "model"}
        return [
            {"role": role_map.get(m.role, "user"), "parts": [m.content]}
            for m in messages
            if m.role != Role.SYSTEM
        ]

    async def _complete(
        self,
        messages: list[Message],
        *,
        system: str | None,
        temperature: float,
        max_tokens: int,
        json_mode: bool,
    ) -> LLMResponse:
        gen_cfg: dict = {"temperature": temperature, "max_output_tokens": max_tokens}
        if json_mode:
            gen_cfg["response_mime_type"] = "application/json"
        model = self._genai.GenerativeModel(
            self.model,
            system_instruction=system or None,
            generation_config=gen_cfg,
        )
        resp = await model.generate_content_async(self._to_contents(messages))
        usage = getattr(resp, "usage_metadata", None)
        return LLMResponse(
            text=resp.text,
            provider=self.provider_name,
            model=self.model,
            prompt_tokens=getattr(usage, "prompt_token_count", 0) if usage else 0,
            completion_tokens=getattr(usage, "candidates_token_count", 0) if usage else 0,
            finish_reason="stop",
            raw={},
        )
