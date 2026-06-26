"""Mock web-search tool.

Returns deterministic, structured results so the workflow can exercise tool
invocation offline. Swap in a real implementation (Tavily, Bing, SerpAPI) behind
the same interface without touching agents.
"""

from __future__ import annotations

from typing import Any


class MockWebSearchTool:
    name = "web_search"
    description = "Search the web for information about a query (mock implementation)."

    async def run(self, query: str, *, top_k: int = 3, **_: Any) -> dict[str, Any]:
        results = [
            {
                "title": f"Result {i + 1} for {query[:40]}",
                "url": f"https://example.com/{i + 1}",
                "snippet": f"Relevant snippet {i + 1} discussing {query[:60]}.",
                "reliability": "medium",
            }
            for i in range(top_k)
        ]
        return {"query": query, "results": results}
