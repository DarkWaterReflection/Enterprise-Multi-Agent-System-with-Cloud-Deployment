"""Optional Retrieval-Augmented Generation (RAG) layer.

Provides document ingestion, embedding, and semantic retrieval behind a single
:class:`VectorStore` protocol. A dependency-free in-memory cosine store is the
default; FAISS and Chroma backends activate when their extras are installed and
``EMA_RETRIEVAL_BACKEND`` selects them.
"""

from enterprise_multi_agent.retrieval.vector_store import (
    Document,
    InMemoryVectorStore,
    VectorStore,
    build_vector_store,
)

__all__ = ["Document", "VectorStore", "InMemoryVectorStore", "build_vector_store"]
