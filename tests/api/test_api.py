import pytest

pytestmark = pytest.mark.api


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"
    assert "x-request-id" in r.headers


def test_status_reports_provider(client):
    r = client.get("/status")
    assert r.status_code == 200
    body = r.json()
    assert body["provider"] == "mock"
    assert body["provider_ready"] is True


def test_agents_listing(client):
    r = client.get("/agents")
    assert r.status_code == 200
    names = {a["name"] for a in r.json()["agents"]}
    assert {"planner", "researcher", "synthesizer"} <= names


def test_chat_runs_workflow(client):
    r = client.post("/chat", json={"message": "Explain RAG in one paragraph."})
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "completed"
    assert body["answer"]
    assert body["workflow_id"]


def test_workflow_endpoint_and_retrieval(client):
    r = client.post("/workflow", json={"query": "What is a vector database?"})
    assert r.status_code == 200
    wid = r.json()["workflow_id"]
    assert r.json()["trace"]

    r2 = client.get(f"/workflow/{wid}")
    assert r2.status_code == 200
    assert r2.json()["workflow_id"] == wid


def test_workflow_not_found(client):
    r = client.get("/workflow/does-not-exist")
    assert r.status_code == 404
    assert r.json()["error"] == "workflow_not_found"


def test_validation_error(client):
    r = client.post("/chat", json={"message": ""})
    assert r.status_code == 422
    assert r.json()["error"] == "validation_error"


def test_metrics_endpoint(client):
    client.post("/workflow", json={"query": "warm up metrics"})
    r = client.get("/metrics")
    assert r.status_code == 200
    assert b"ema_http_requests_total" in r.content


def test_graph_diagram(client):
    r = client.get("/workflow/graph/diagram")
    assert r.status_code == 200
    assert r.json()["format"] == "mermaid"


def test_openapi_schema(client):
    r = client.get("/openapi.json")
    assert r.status_code == 200
    assert "/chat" in r.json()["paths"]
