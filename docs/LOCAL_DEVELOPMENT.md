# Local Development Guide

## Setup

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -e ".[dev]"            # add ,all for every provider SDK
cp .env.example .env               # optional; defaults work with the mock provider
```

Requires Python 3.11+ (developed/tested on 3.13 too).

## Everyday commands (`make help`)

| Command | Action |
| --- | --- |
| `make run` | API with hot reload on :8080 |
| `make test` | Full suite, offline (`EMA_LLM_PROVIDER=mock`) |
| `make test-cov` | Tests + coverage report |
| `make lint` / `make fmt` | ruff check / autofix+format |
| `make type` | mypy |
| `make docker-build` / `make docker-run` | Build / run the container |
| `python -m enterprise_multi_agent ask "…"` | One-shot workflow to stdout |
| `python -m enterprise_multi_agent graph` | Print the Mermaid diagram |

## Switching providers

Everything is config — no code changes:

```bash
# Anthropic (default)
export EMA_LLM_PROVIDER=anthropic EMA_LLM_MODEL=claude-opus-4-8 ANTHROPIC_API_KEY=sk-...
# OpenAI
export EMA_LLM_PROVIDER=openai EMA_LLM_MODEL=gpt-4o-mini OPENAI_API_KEY=sk-...
# Local Ollama (OpenAI-compatible)
export EMA_LLM_PROVIDER=ollama EMA_LLM_MODEL=llama3.1 OLLAMA_BASE_URL=http://localhost:11434/v1
# Offline / CI
export EMA_LLM_PROVIDER=mock
```

## Testing strategy

| Layer | Location | What it covers |
| --- | --- | --- |
| Unit | `tests/unit/` | Agents (incl. fallbacks), LLM factory/parsing |
| Integration | `tests/integration/` | Full graph, orchestrator, memory, Mermaid |
| API | `tests/api/` | Every endpoint via `TestClient`, validation, 404, metrics |
| E2E | CLI `ask` + CI container smoke | Real process / container path |
| Load | `tests/load/locustfile.py` | Concurrency against a deployed URL |

All tests run **offline and deterministically** via the mock provider, so CI needs
no secrets. `pytest` markers: `unit`, `integration`, `api`, `e2e`.

## Conventions

- Async everywhere on the request path.
- Type hints throughout; ruff (E/F/I/B/UP/ASYNC) + mypy.
- New capability provider → implement the Protocol, register in the factory, add a
  mock branch, add tests. Never import a vendor SDK outside `llm/providers/`.

## Project layout

See the [folder structure](../README.md#6-folder-structure) in the README and the
[architecture doc](ARCHITECTURE.md) for the layer map and seams.
