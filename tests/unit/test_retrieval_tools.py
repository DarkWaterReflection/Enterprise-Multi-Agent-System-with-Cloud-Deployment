import pytest

from enterprise_multi_agent.retrieval.vector_store import (
    Document,
    InMemoryVectorStore,
    build_vector_store,
)
from enterprise_multi_agent.tools import default_registry
from enterprise_multi_agent.tools.web_search import MockWebSearchTool

pytestmark = pytest.mark.unit


async def test_vector_store_semantic_ranking():
    store = InMemoryVectorStore()
    await store.add(
        [
            Document(id="1", text="FAISS is a library for efficient similarity search"),
            Document(id="2", text="Bananas are a yellow tropical fruit"),
            Document(id="3", text="Chroma is an open-source embedding database"),
        ]
    )
    results = await store.search("vector similarity search database", top_k=2)
    assert len(results) == 2
    # The fruit document should not be the top hit.
    assert results[0].id in {"1", "3"}
    assert all(r.score >= 0 for r in results)


async def test_vector_store_empty():
    assert await InMemoryVectorStore().search("anything") == []


def test_build_vector_store_falls_back_to_in_memory():
    assert isinstance(build_vector_store("faiss"), InMemoryVectorStore)


async def test_mock_web_search_tool():
    tool = MockWebSearchTool()
    out = await tool.run("retrieval augmented generation", top_k=2)
    assert len(out["results"]) == 2
    assert out["results"][0]["url"].startswith("http")


def test_registry_describe():
    reg = default_registry()
    assert "web_search" in reg.names()
    assert reg.get("web_search") is not None
    assert any(d["name"] == "web_search" for d in reg.describe())
