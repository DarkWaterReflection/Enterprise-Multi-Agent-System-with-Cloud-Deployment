"""Centralized, typed application configuration.

All settings are read from environment variables (prefix ``EMA_``) or a local
``.env`` file. Provider credentials use their conventional, un-prefixed names
(e.g. ``ANTHROPIC_API_KEY``) so the container is drop-in compatible with secret
managers (GCP Secret Manager, Azure Key Vault).

``get_settings()`` is cached so the whole process shares a single immutable
configuration object — the canonical dependency-injection seam for the app.
"""

from __future__ import annotations

from enum import Enum
from functools import lru_cache

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Environment(str, Enum):
    LOCAL = "local"
    STAGING = "staging"
    PRODUCTION = "production"


class LLMProvider(str, Enum):
    ANTHROPIC = "anthropic"
    OPENAI = "openai"
    GEMINI = "gemini"
    AZURE_OPENAI = "azure_openai"
    OLLAMA = "ollama"
    OPENROUTER = "openrouter"
    MOCK = "mock"


class RetrievalBackend(str, Enum):
    FAISS = "faiss"
    CHROMA = "chroma"


class Settings(BaseSettings):
    """Typed application settings. Immutable after construction."""

    model_config = SettingsConfigDict(
        env_prefix="EMA_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        frozen=True,
    )

    # --- Application ---------------------------------------------------------
    environment: Environment = Environment.LOCAL
    log_level: str = "INFO"
    log_json: bool = True
    api_prefix: str = ""
    cors_origins: str = "*"
    app_name: str = "enterprise-multi-agent"

    # --- LLM -----------------------------------------------------------------
    llm_provider: LLMProvider = LLMProvider.ANTHROPIC
    llm_model: str = "claude-opus-4-8"
    llm_temperature: float = 0.2
    llm_max_tokens: int = 2048
    llm_timeout_seconds: int = 60
    llm_max_retries: int = 3

    # --- Provider credentials (conventional names, no EMA_ prefix) -----------
    anthropic_api_key: str = Field(default="", alias="ANTHROPIC_API_KEY")
    openai_api_key: str = Field(default="", alias="OPENAI_API_KEY")
    google_api_key: str = Field(default="", alias="GOOGLE_API_KEY")
    azure_openai_api_key: str = Field(default="", alias="AZURE_OPENAI_API_KEY")
    azure_openai_endpoint: str = Field(default="", alias="AZURE_OPENAI_ENDPOINT")
    azure_openai_api_version: str = Field(default="2024-06-01", alias="AZURE_OPENAI_API_VERSION")
    azure_openai_deployment: str = Field(default="", alias="AZURE_OPENAI_DEPLOYMENT")
    ollama_base_url: str = Field(default="http://localhost:11434/v1", alias="OLLAMA_BASE_URL")
    openrouter_api_key: str = Field(default="", alias="OPENROUTER_API_KEY")
    openrouter_base_url: str = Field(
        default="https://openrouter.ai/api/v1", alias="OPENROUTER_BASE_URL"
    )

    # --- Retrieval -----------------------------------------------------------
    retrieval_enabled: bool = False
    retrieval_backend: RetrievalBackend = RetrievalBackend.FAISS
    retrieval_top_k: int = 4
    embedding_provider: str = "mock"

    # --- Workflow ------------------------------------------------------------
    max_plan_steps: int = 6
    max_agent_retries: int = 2
    enable_critic: bool = True
    enable_parallel_research: bool = True
    hitl_enabled: bool = False

    # --- Observability -------------------------------------------------------
    metrics_enabled: bool = True
    tracing_enabled: bool = False

    @field_validator("log_level")
    @classmethod
    def _upper_log_level(cls, v: str) -> str:
        v = v.upper()
        if v not in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}:
            raise ValueError(f"invalid log level: {v}")
        return v

    @property
    def is_production(self) -> bool:
        return self.environment == Environment.PRODUCTION

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    def credential_for(self, provider: LLMProvider) -> str:
        """Return the primary credential for a provider (for readiness checks)."""
        return {
            LLMProvider.ANTHROPIC: self.anthropic_api_key,
            LLMProvider.OPENAI: self.openai_api_key,
            LLMProvider.GEMINI: self.google_api_key,
            LLMProvider.AZURE_OPENAI: self.azure_openai_api_key,
            LLMProvider.OPENROUTER: self.openrouter_api_key,
            LLMProvider.OLLAMA: "local",  # no key required
            LLMProvider.MOCK: "mock",
        }.get(provider, "")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the process-wide cached settings instance."""
    return Settings()
