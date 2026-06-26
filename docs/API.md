# API Documentation

Base URL (local): `http://localhost:8080`. Interactive docs at `/docs` (Swagger)
and `/redoc`. Machine-readable schema at `/openapi.json`.

All responses include `x-request-id` and `x-process-time-ms` headers. Errors use
a consistent envelope: `{"error": "<code>", "detail": <any>, "request_id": "<id>"}`.

## Execution

### `POST /chat`
Conversational entry point; runs the full workflow.
```json
// request
{ "message": "Compare FAISS and Chroma for RAG.", "session_id": null, "stream": false }
// response 200
{ "workflow_id": "…", "session_id": "…", "answer": "## Answer …",
  "status": "completed", "sources": [{"title":"…","url":"…","reliability":"high"}],
  "metadata": { "duration_ms": 12.3, "research_count": 2, "revision_count": 0 } }
```
Set `"stream": true` for Server-Sent Events (`text/event-stream`), one
`data: {"node": "...", "update": {...}}` per node, terminated by `data: [DONE]`.

### `POST /workflow`
Runs a workflow and returns the **full** record including `plan` and `trace`.
```json
{ "query": "Explain RAG.", "session_id": null }
```

### `POST /execute`
Single-shot run accepting caller-supplied `workflow_id` / `session_id`
(idempotency-friendly).

### `GET /workflow/{id}`
Fetch a previously executed workflow. `404 workflow_not_found` if unknown.

## Introspection

### `GET /agents`
Lists agents and their roles.

### `GET /workflow/graph/diagram`
Returns `{"format":"mermaid","diagram":"graph TD …"}`.

## Operations

| Endpoint | Use |
| --- | --- |
| `GET /health` | Liveness — cheap, no downstream calls. `{status, version, environment}` |
| `GET /status` | Readiness — provider, model, `provider_ready` (credential present), feature flags, workflow count |
| `GET /metrics` | Prometheus text exposition |

## Examples

```bash
# Streamed chat
curl -N localhost:8080/chat -H 'content-type: application/json' \
  -d '{"message":"Summarize the CAP theorem.","stream":true}'

# Full workflow record, then re-fetch by id
WID=$(curl -s localhost:8080/workflow -H 'content-type: application/json' \
  -d '{"query":"What is LangGraph?"}' | jq -r .workflow_id)
curl -s localhost:8080/workflow/$WID | jq '.trace'
```

## Validation & limits

- `message` / `query`: 1–8000 chars (HTTP 422 on violation).
- Optional in-process rate limiter (`api/dependencies.py::RateLimiter`,
  default 60 req/60s/IP) — attach to routes as a dependency to enable. Back it
  with Redis for multi-instance deployments.
