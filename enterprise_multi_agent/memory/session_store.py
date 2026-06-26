"""Session and workflow-history storage.

Defines an async :class:`SessionStore` protocol and a thread-safe in-memory
implementation suitable for a single Cloud Run instance or local development.
The protocol is the seam for a production backend (Firestore, Redis, Cosmos DB)
— swap the implementation without touching callers.
"""

from __future__ import annotations

import asyncio
import time
from collections import deque
from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass(slots=True)
class Turn:
    role: str
    content: str
    ts: float = field(default_factory=time.time)


@dataclass(slots=True)
class WorkflowRecord:
    workflow_id: str
    session_id: str
    query: str
    status: str = "running"
    answer: str | None = None
    trace: list[dict[str, Any]] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)


class SessionStore(Protocol):
    async def append_turn(self, session_id: str, turn: Turn) -> None: ...
    async def history(self, session_id: str, limit: int = 20) -> list[Turn]: ...
    async def save_workflow(self, record: WorkflowRecord) -> None: ...
    async def get_workflow(self, workflow_id: str) -> WorkflowRecord | None: ...
    async def list_workflows(self, limit: int = 50) -> list[WorkflowRecord]: ...


class InMemorySessionStore:
    """In-process store. History is bounded per session to cap memory use."""

    def __init__(self, max_history: int = 100, max_workflows: int = 1000) -> None:
        self._sessions: dict[str, deque[Turn]] = {}
        self._workflows: dict[str, WorkflowRecord] = {}
        self._order: deque[str] = deque(maxlen=max_workflows)
        self._max_history = max_history
        self._lock = asyncio.Lock()

    async def append_turn(self, session_id: str, turn: Turn) -> None:
        async with self._lock:
            dq = self._sessions.setdefault(session_id, deque(maxlen=self._max_history))
            dq.append(turn)

    async def history(self, session_id: str, limit: int = 20) -> list[Turn]:
        async with self._lock:
            dq = self._sessions.get(session_id)
            return list(dq)[-limit:] if dq else []

    async def save_workflow(self, record: WorkflowRecord) -> None:
        async with self._lock:
            record.updated_at = time.time()
            if record.workflow_id not in self._workflows:
                if len(self._order) == self._order.maxlen:
                    self._workflows.pop(self._order[0], None)
                self._order.append(record.workflow_id)
            self._workflows[record.workflow_id] = record

    async def get_workflow(self, workflow_id: str) -> WorkflowRecord | None:
        async with self._lock:
            return self._workflows.get(workflow_id)

    async def list_workflows(self, limit: int = 50) -> list[WorkflowRecord]:
        async with self._lock:
            records = sorted(
                self._workflows.values(), key=lambda r: r.created_at, reverse=True
            )
            return records[:limit]


_STORE: InMemorySessionStore | None = None


def get_session_store() -> InMemorySessionStore:
    """Process-wide singleton session store (DI seam for the API layer)."""
    global _STORE
    if _STORE is None:
        _STORE = InMemorySessionStore()
    return _STORE
