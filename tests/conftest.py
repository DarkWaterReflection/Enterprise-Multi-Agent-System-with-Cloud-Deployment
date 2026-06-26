"""Shared pytest fixtures.

The entire suite runs against the deterministic ``mock`` provider, so it needs
no API keys and no network — exactly how it runs in CI.
"""

from __future__ import annotations

import os

# Force offline provider BEFORE any app import reads settings.
os.environ.setdefault("EMA_LLM_PROVIDER", "mock")
os.environ.setdefault("EMA_LLM_MODEL", "mock-model")
os.environ.setdefault("EMA_ENVIRONMENT", "local")
os.environ.setdefault("EMA_LOG_JSON", "false")

import pytest  # noqa: E402

from enterprise_multi_agent.config.settings import Settings  # noqa: E402
from enterprise_multi_agent.llm.factory import build_llm  # noqa: E402
from enterprise_multi_agent.memory.session_store import InMemorySessionStore  # noqa: E402
from enterprise_multi_agent.services.orchestrator import Orchestrator  # noqa: E402


@pytest.fixture
def settings() -> Settings:
    return Settings(llm_provider="mock", llm_model="mock-model", environment="local")


@pytest.fixture
def llm(settings):
    return build_llm(settings)


@pytest.fixture
def orchestrator(settings) -> Orchestrator:
    return Orchestrator(settings, InMemorySessionStore())


@pytest.fixture
def client():
    from fastapi.testclient import TestClient

    from enterprise_multi_agent.api.app import create_app

    with TestClient(create_app()) as c:
        yield c
