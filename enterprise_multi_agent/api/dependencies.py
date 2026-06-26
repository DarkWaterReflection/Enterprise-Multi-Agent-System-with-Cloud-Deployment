"""FastAPI dependencies: orchestrator/settings injection + simple rate limiting."""

from __future__ import annotations

import time
from collections import defaultdict, deque

from fastapi import Depends, Request

from enterprise_multi_agent.api.errors import APIError
from enterprise_multi_agent.config.settings import Settings, get_settings
from enterprise_multi_agent.services.orchestrator import Orchestrator, get_orchestrator


def settings_dep() -> Settings:
    return get_settings()


def orchestrator_dep() -> Orchestrator:
    return get_orchestrator()


class RateLimiter:
    """Fixed-window-ish sliding limiter, per client IP. In-process only.

    For multi-instance deployments back this with Redis; the interface stays
    identical. Disabled by default; enable by adding the dependency to a route.
    """

    def __init__(self, max_requests: int = 60, window_seconds: int = 60) -> None:
        self.max = max_requests
        self.window = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    async def __call__(self, request: Request) -> None:
        client = request.client.host if request.client else "anonymous"
        now = time.time()
        dq = self._hits[client]
        while dq and dq[0] < now - self.window:
            dq.popleft()
        if len(dq) >= self.max:
            raise APIError(
                "rate_limited",
                status_code=429,
                detail=f"Max {self.max} requests per {self.window}s.",
            )
        dq.append(now)


rate_limiter = RateLimiter()

OrchestratorDep = Depends(orchestrator_dep)
SettingsDep = Depends(settings_dep)
