"""Request/response models — the API's typed, validated contract."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=8000, description="User message")
    session_id: str | None = Field(None, description="Conversation/session id for continuity")
    stream: bool = Field(False, description="Stream node updates via SSE")

    model_config = {
        "json_schema_extra": {
            "example": {"message": "Compare FAISS and Chroma for RAG.", "session_id": None}
        }
    }


class WorkflowRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=8000)
    session_id: str | None = None


class ExecuteRequest(BaseModel):
    """Low-level single-shot execution (alias of workflow with explicit ids)."""

    query: str = Field(..., min_length=1, max_length=8000)
    session_id: str | None = None
    workflow_id: str | None = None


class SourceModel(BaseModel):
    title: str = ""
    url: str = ""
    reliability: str = "unknown"


class WorkflowResponse(BaseModel):
    workflow_id: str
    session_id: str
    query: str
    status: str
    answer: str | None = None
    sources: list[SourceModel] = Field(default_factory=list)
    trace: list[dict[str, Any]] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class ChatResponse(BaseModel):
    workflow_id: str
    session_id: str
    answer: str
    status: str
    sources: list[SourceModel] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class AgentInfo(BaseModel):
    name: str
    role: str


class AgentsResponse(BaseModel):
    agents: list[AgentInfo]
    count: int


class HealthResponse(BaseModel):
    status: str = "ok"
    version: str
    environment: str


class StatusResponse(BaseModel):
    status: str
    version: str
    environment: str
    provider: str
    model: str
    provider_ready: bool
    critic_enabled: bool
    retrieval_enabled: bool
    workflows_recorded: int


class ErrorResponse(BaseModel):
    error: str
    detail: str | None = None
    request_id: str | None = None
