"""Pydantic schemas shared across agents.

These models validate the JSON that LLMs return, so a malformed plan or a
hallucinated field surfaces as a clear validation error inside the owning agent
(which can then retry) rather than corrupting downstream state.
"""

from __future__ import annotations

from pydantic import BaseModel, Field


class PlanStep(BaseModel):
    id: int
    description: str
    agent: str = Field(default="researcher", description="Downstream agent for this step")


class Plan(BaseModel):
    goal: str
    rationale: str = ""
    steps: list[PlanStep] = Field(default_factory=list)

    @property
    def research_steps(self) -> list[PlanStep]:
        return [s for s in self.steps if s.agent == "researcher"]


class Source(BaseModel):
    title: str = ""
    url: str = ""
    reliability: str = "unknown"


class ResearchResult(BaseModel):
    step_id: int = 0
    summary: str = ""
    findings: list[str] = Field(default_factory=list)
    sources: list[Source] = Field(default_factory=list)


class Critique(BaseModel):
    approved: bool = True
    score: float = 1.0
    issues: list[str] = Field(default_factory=list)
    suggestions: list[str] = Field(default_factory=list)
