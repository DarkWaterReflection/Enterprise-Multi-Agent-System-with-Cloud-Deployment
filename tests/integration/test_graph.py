import pytest

from enterprise_multi_agent.graph.builder import build_deps, build_graph, render_mermaid
from enterprise_multi_agent.graph.state import new_state

pytestmark = pytest.mark.integration


async def test_graph_end_to_end(settings):
    deps = build_deps(settings)
    graph = build_graph(deps)
    state = new_state("Compare FAISS and Chroma", session_id="s1")
    final = await graph.ainvoke(state, config={"configurable": {"thread_id": "s1"}})
    assert final["status"] == "completed"
    assert final["answer"]
    assert final["plan"]["steps"]
    assert len(final["research"]) >= 1
    # Trace accumulated across plan/research/synthesize/critic/finalize.
    agents_in_trace = {t.get("agent") for t in final["trace"]}
    assert {"planner", "researcher", "synthesizer", "finalize"} <= agents_in_trace


async def test_graph_without_critic(settings):
    s = settings.model_copy(update={"enable_critic": False})
    final = await build_graph(build_deps(s)).ainvoke(
        new_state("q", session_id="s2"), config={"configurable": {"thread_id": "s2"}}
    )
    assert final["status"] == "completed"
    assert "critic" not in {t.get("agent") for t in final["trace"]}


async def test_orchestrator_records_workflow(orchestrator):
    rec = await orchestrator.run("What is LangGraph?", session_id="sess-1")
    assert rec.status == "completed"
    assert rec.answer
    fetched = await orchestrator.store.get_workflow(rec.workflow_id)
    assert fetched is not None
    history = await orchestrator.store.history("sess-1")
    assert len(history) == 2  # user + assistant


def test_render_mermaid(settings):
    diagram = render_mermaid(build_graph(build_deps(settings)))
    assert "plan" in diagram and "synthesize" in diagram


async def test_orchestrator_stream_emits_nodes(orchestrator):
    nodes_seen = []
    async for event in orchestrator.stream("Stream this workflow", session_id="stream-1"):
        nodes_seen.append(event["node"])
    assert {"plan", "research", "synthesize", "finalize"} <= set(nodes_seen)


async def test_retrieval_enabled_path(settings):
    from enterprise_multi_agent.retrieval.vector_store import Document, InMemoryVectorStore

    s = settings.model_copy(update={"retrieval_enabled": True})
    store = InMemoryVectorStore()
    await store.add([Document(id="1", text="FAISS enables fast vector similarity search")])
    deps = build_deps(s, vector_store=store)
    final = await build_graph(deps).ainvoke(
        new_state("What is FAISS?", session_id="rag-1"),
        config={"configurable": {"thread_id": "rag-1"}},
    )
    assert final["status"] == "completed"
