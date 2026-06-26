"""HTTP routes for the multi-agent platform."""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends, Response
from fastapi.responses import StreamingResponse

from enterprise_multi_agent import __version__
from enterprise_multi_agent.api.dependencies import orchestrator_dep, settings_dep
from enterprise_multi_agent.api.errors import APIError
from enterprise_multi_agent.api.models import (
    AgentInfo,
    AgentsResponse,
    ChatRequest,
    ChatResponse,
    ExecuteRequest,
    HealthResponse,
    StatusResponse,
    WorkflowRequest,
    WorkflowResponse,
)
from enterprise_multi_agent.config.settings import Settings
from enterprise_multi_agent.graph.builder import render_mermaid
from enterprise_multi_agent.memory.session_store import WorkflowRecord, get_session_store
from enterprise_multi_agent.monitoring.metrics import metrics_response
from enterprise_multi_agent.services.orchestrator import Orchestrator

router = APIRouter()


def _to_workflow_response(rec: WorkflowRecord) -> WorkflowResponse:
    return WorkflowResponse(
        workflow_id=rec.workflow_id,
        session_id=rec.session_id,
        query=rec.query,
        status=rec.status,
        answer=rec.answer,
        sources=(rec.metadata or {}).get("sources", []),
        trace=rec.trace,
        metadata={k: v for k, v in (rec.metadata or {}).items() if k != "sources"},
    )


# --- Health / status / metrics ------------------------------------------------
@router.get("/health", response_model=HealthResponse, tags=["ops"])
async def health(settings: Settings = Depends(settings_dep)) -> HealthResponse:
    """Liveness probe — cheap, no downstream calls."""
    return HealthResponse(
        status="ok", version=__version__, environment=settings.environment.value
    )


@router.get("/status", response_model=StatusResponse, tags=["ops"])
async def status_(
    settings: Settings = Depends(settings_dep),
    orch: Orchestrator = Depends(orchestrator_dep),
) -> StatusResponse:
    """Readiness/detail probe — reports config and provider credential presence."""
    workflows = await get_session_store().list_workflows(limit=1000)
    return StatusResponse(
        status="ready",
        version=__version__,
        environment=settings.environment.value,
        provider=settings.llm_provider.value,
        model=settings.llm_model,
        provider_ready=bool(settings.credential_for(settings.llm_provider)),
        critic_enabled=settings.enable_critic,
        retrieval_enabled=settings.retrieval_enabled,
        workflows_recorded=len(workflows),
    )


@router.get("/metrics", tags=["ops"], include_in_schema=False)
async def metrics() -> Response:
    body, content_type = metrics_response()
    return Response(content=body, media_type=content_type)


@router.get("/agents", response_model=AgentsResponse, tags=["agents"])
async def agents(orch: Orchestrator = Depends(orchestrator_dep)) -> AgentsResponse:
    info = [AgentInfo(**a) for a in orch.agents_info()]
    return AgentsResponse(agents=info, count=len(info))


# --- Execution ----------------------------------------------------------------
@router.post("/chat", response_model=ChatResponse, tags=["execution"])
async def chat(
    req: ChatRequest, orch: Orchestrator = Depends(orchestrator_dep)
) -> ChatResponse | StreamingResponse:
    """Conversational endpoint. Runs the full multi-agent workflow."""
    if req.stream:
        return await _stream_chat(req, orch)
    rec = await orch.run(req.message, session_id=req.session_id)
    return ChatResponse(
        workflow_id=rec.workflow_id,
        session_id=rec.session_id,
        answer=rec.answer or "",
        status=rec.status,
        sources=(rec.metadata or {}).get("sources", []),
        metadata={k: v for k, v in (rec.metadata or {}).items() if k != "sources"},
    )


async def _stream_chat(req: ChatRequest, orch: Orchestrator) -> StreamingResponse:
    async def event_gen():
        async for event in orch.stream(req.message, session_id=req.session_id):
            yield f"data: {json.dumps(event)}\n\n"
        yield "data: [DONE]\n\n"

    return StreamingResponse(event_gen(), media_type="text/event-stream")


@router.post("/workflow", response_model=WorkflowResponse, tags=["execution"])
async def run_workflow(
    req: WorkflowRequest, orch: Orchestrator = Depends(orchestrator_dep)
) -> WorkflowResponse:
    """Run a workflow and return the full record (plan, trace, sources)."""
    rec = await orch.run(req.query, session_id=req.session_id)
    return _to_workflow_response(rec)


@router.post("/execute", response_model=WorkflowResponse, tags=["execution"])
async def execute(
    req: ExecuteRequest, orch: Orchestrator = Depends(orchestrator_dep)
) -> WorkflowResponse:
    """Single-shot execution with caller-supplied ids (idempotency-friendly)."""
    rec = await orch.run(req.query, session_id=req.session_id, workflow_id=req.workflow_id)
    return _to_workflow_response(rec)


@router.get("/workflow/{workflow_id}", response_model=WorkflowResponse, tags=["execution"])
async def get_workflow(workflow_id: str) -> WorkflowResponse:
    """Fetch a previously executed workflow by id."""
    rec = await get_session_store().get_workflow(workflow_id)
    if rec is None:
        raise APIError("workflow_not_found", status_code=404, detail=workflow_id)
    return _to_workflow_response(rec)


# --- Visualization ------------------------------------------------------------
@router.get("/workflow/graph/diagram", tags=["agents"])
async def workflow_diagram(orch: Orchestrator = Depends(orchestrator_dep)) -> dict:
    """Return the compiled graph as a Mermaid diagram for visualization."""
    return {"format": "mermaid", "diagram": render_mermaid(orch.graph)}
