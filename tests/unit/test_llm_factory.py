import pytest

from enterprise_multi_agent.llm.base import Message, Role
from enterprise_multi_agent.llm.factory import InstrumentedLLM, build_llm

pytestmark = pytest.mark.unit


def test_build_llm_returns_instrumented_mock(settings):
    llm = build_llm(settings)
    assert isinstance(llm, InstrumentedLLM)
    assert llm.provider_name == "mock"


async def test_mock_planner_role_returns_json(settings):
    llm = build_llm(settings)
    resp = await llm.generate(
        [Message(Role.USER, "Plan a trip to Mars")],
        system="AGENT_ROLE: planner",
        json_mode=True,
    )
    data = resp.json()
    assert "steps" in data and len(data["steps"]) >= 1
    assert resp.total_tokens > 0


async def test_response_json_strips_code_fences():
    from enterprise_multi_agent.llm.base import LLMResponse

    r = LLMResponse(text='```json\n{"a": 1}\n```', provider="mock", model="m")
    assert r.json() == {"a": 1}
