"""Async tool interface and a simple registry."""

from __future__ import annotations

from typing import Any, Protocol


class Tool(Protocol):
    name: str
    description: str

    async def run(self, query: str, **kwargs: Any) -> dict[str, Any]: ...


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, Tool] = {}

    def register(self, tool: Tool) -> None:
        self._tools[tool.name] = tool

    def get(self, name: str) -> Tool | None:
        return self._tools.get(name)

    def names(self) -> list[str]:
        return list(self._tools)

    def describe(self) -> list[dict[str, str]]:
        return [{"name": t.name, "description": t.description} for t in self._tools.values()]


def default_registry() -> ToolRegistry:
    from enterprise_multi_agent.tools.web_search import MockWebSearchTool

    reg = ToolRegistry()
    reg.register(MockWebSearchTool())
    return reg
