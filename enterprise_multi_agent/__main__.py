"""CLI entry point.

Usage:
    python -m enterprise_multi_agent serve            # run the API (uvicorn)
    python -m enterprise_multi_agent ask "question"   # one-shot workflow to stdout
    python -m enterprise_multi_agent graph            # print the Mermaid diagram
"""

from __future__ import annotations

import asyncio
import json
import os
import sys


def _serve() -> None:
    import uvicorn

    uvicorn.run(
        "enterprise_multi_agent.api.app:app",
        host=os.getenv("HOST", "0.0.0.0"),
        port=int(os.getenv("PORT", "8080")),
        reload=os.getenv("EMA_RELOAD", "false").lower() == "true",
    )


async def _ask(query: str) -> None:
    from enterprise_multi_agent.services.orchestrator import get_orchestrator

    rec = await get_orchestrator().run(query)
    print(json.dumps({"status": rec.status, "answer": rec.answer, "trace": rec.trace}, indent=2))


def _graph() -> None:
    from enterprise_multi_agent.graph.builder import render_mermaid
    from enterprise_multi_agent.services.orchestrator import get_orchestrator

    print(render_mermaid(get_orchestrator().graph))


def main() -> None:
    args = sys.argv[1:]
    cmd = args[0] if args else "serve"
    if cmd == "serve":
        _serve()
    elif cmd == "ask" and len(args) > 1:
        asyncio.run(_ask(" ".join(args[1:])))
    elif cmd == "graph":
        _graph()
    else:
        print(__doc__)
        sys.exit(1)


if __name__ == "__main__":
    main()
