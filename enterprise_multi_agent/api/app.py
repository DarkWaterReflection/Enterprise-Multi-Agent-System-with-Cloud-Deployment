"""FastAPI application factory.

Wires logging, tracing, CORS, a request-id + metrics middleware, error handlers,
and the route table. ``create_app`` is import-safe (no network calls at import
time) so it works under uvicorn, gunicorn, and the test client alike.
"""

from __future__ import annotations

import time
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from enterprise_multi_agent import __version__
from enterprise_multi_agent.api.errors import register_error_handlers
from enterprise_multi_agent.api.routes import router
from enterprise_multi_agent.config.settings import get_settings
from enterprise_multi_agent.monitoring.logging import bind_context, configure_logging, get_logger
from enterprise_multi_agent.monitoring.metrics import REQUEST_LATENCY, REQUESTS
from enterprise_multi_agent.monitoring.tracing import configure_tracing

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    configure_logging(level=settings.log_level, json_logs=settings.log_json)
    configure_tracing(app, settings.app_name, settings.tracing_enabled)
    # Warm the orchestrator (and thus the graph) so the first request is fast.
    from enterprise_multi_agent.services.orchestrator import get_orchestrator

    get_orchestrator()
    logger.info(
        "app_startup",
        version=__version__,
        environment=settings.environment.value,
        provider=settings.llm_provider.value,
        model=settings.llm_model,
    )
    yield
    logger.info("app_shutdown")


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="Enterprise Multi-Agent System",
        description=(
            "Production-grade multi-agent AI platform (Planner → Research → "
            "Synthesizer, with an optional Critic revision loop) built on "
            "LangGraph and exposed as a REST API."
        ),
        version=__version__,
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def observability_mw(request: Request, call_next):
        request_id = request.headers.get("x-request-id", uuid.uuid4().hex)
        request.state.request_id = request_id
        bind_context(request_id=request_id)
        start = time.perf_counter()
        path = request.url.path
        try:
            response = await call_next(request)
            status_code = response.status_code
        finally:
            elapsed = time.perf_counter() - start
            # Use route template when available to avoid metric cardinality blowup.
            route = request.scope.get("route")
            label_path = getattr(route, "path", path)
            REQUEST_LATENCY.labels(request.method, label_path).observe(elapsed)
        REQUESTS.labels(request.method, label_path, str(status_code)).inc()
        response.headers["x-request-id"] = request_id
        response.headers["x-process-time-ms"] = f"{elapsed * 1000:.1f}"
        return response

    register_error_handlers(app)
    app.include_router(router, prefix=settings.api_prefix)

    @app.get("/", include_in_schema=False)
    async def root() -> dict:
        return {
            "name": "enterprise-multi-agent",
            "version": __version__,
            "docs": "/docs",
            "health": "/health",
        }

    return app


app = create_app()
