"""Tool layer: callable capabilities agents can invoke.

Tools share a small async :class:`Tool` interface so a Tool-Selection agent (or
the Research agent) can pick among them by name. A deterministic mock web-search
tool ships by default so the system runs offline.
"""

from enterprise_multi_agent.tools.registry import Tool, ToolRegistry, default_registry
from enterprise_multi_agent.tools.web_search import MockWebSearchTool

__all__ = ["Tool", "ToolRegistry", "default_registry", "MockWebSearchTool"]
