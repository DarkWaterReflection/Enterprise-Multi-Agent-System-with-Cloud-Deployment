import pytest

from enterprise_multi_agent.agents.critic import CriticAgent
from enterprise_multi_agent.agents.planner.planner import PlannerAgent
from enterprise_multi_agent.agents.researcher.researcher import ResearchAgent
from enterprise_multi_agent.agents.schemas import PlanStep, ResearchResult, Source
from enterprise_multi_agent.agents.synthesizer.synthesizer import SynthesizerAgent

pytestmark = pytest.mark.unit


async def test_planner_produces_plan_with_synthesizer_step(llm):
    plan, result = await PlannerAgent(llm).plan("Explain vector databases")
    assert plan.goal
    assert plan.research_steps, "expected at least one research step"
    assert any(s.agent == "synthesizer" for s in plan.steps)
    assert result.agent == "planner"
    assert result.latency_ms >= 0


async def test_planner_fallback_on_garbage(monkeypatch, llm):
    agent = PlannerAgent(llm)

    async def fake_invoke(*a, **k):
        from enterprise_multi_agent.agents.base import AgentResult
        from enterprise_multi_agent.llm.base import LLMResponse

        return LLMResponse(text="not json", provider="mock", model="m"), AgentResult(
            agent="planner", output=None, latency_ms=1.0
        )

    monkeypatch.setattr(agent, "_invoke", fake_invoke)
    plan, result = await agent.plan("anything")
    assert result.metadata.get("fallback") == "parse_error"
    assert len(plan.steps) == 2


async def test_researcher_returns_findings(llm):
    step = PlanStep(id=1, description="Research RAG", agent="researcher")
    research, result = await ResearchAgent(llm).research(step, query="What is RAG?")
    assert research.step_id == 1
    assert research.findings


async def test_synthesizer_dedupes_sources(llm):
    research = [
        ResearchResult(
            step_id=1,
            summary="s1",
            findings=["a"],
            sources=[Source(title="X", url="http://x")],
        ),
        ResearchResult(
            step_id=2,
            summary="s2",
            findings=["b"],
            sources=[Source(title="X", url="http://x")],  # dup
        ),
    ]
    answer, result, sources = await SynthesizerAgent(llm).synthesize("q", research)
    assert answer
    assert len(sources) == 1


async def test_critic_returns_critique(llm):
    critique, result = await CriticAgent(llm).review("q", "draft answer", ["finding"])
    assert isinstance(critique.approved, bool)
    assert 0.0 <= critique.score <= 1.0
