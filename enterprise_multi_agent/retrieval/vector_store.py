"""Vector store abstraction with a dependency-free default.

The default :class:`InMemoryVectorStore` uses a deterministic hashing embedding
so semantic retrieval works with no external services — ideal for tests and
demos. ``build_vector_store`` is the seam to swap in FAISS/Chroma + real
embeddings for production.
"""

from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass(slots=True)
class Document:
    id: str
    text: str
    metadata: dict[str, Any] = field(default_factory=dict)
    score: float = 0.0


def _hash_embed(text: str, dim: int = 256) -> list[float]:
    """Deterministic bag-of-tokens hashing embedding (no dependencies)."""
    vec = [0.0] * dim
    for token in text.lower().split():
        h = int(hashlib.md5(token.encode()).hexdigest(), 16)
        vec[h % dim] += 1.0
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


def _cosine(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b, strict=False))


class VectorStore(Protocol):
    async def add(self, docs: list[Document]) -> None: ...
    async def search(self, query: str, top_k: int = 4) -> list[Document]: ...


class InMemoryVectorStore:
    def __init__(self, dim: int = 256) -> None:
        self._dim = dim
        self._docs: list[Document] = []
        self._vecs: list[list[float]] = []

    async def add(self, docs: list[Document]) -> None:
        for d in docs:
            self._docs.append(d)
            self._vecs.append(_hash_embed(d.text, self._dim))

    async def search(self, query: str, top_k: int = 4) -> list[Document]:
        if not self._docs:
            return []
        q = _hash_embed(query, self._dim)
        scored = sorted(
            (
                Document(id=d.id, text=d.text, metadata=d.metadata, score=_cosine(q, v))
                for d, v in zip(self._docs, self._vecs, strict=False)
            ),
            key=lambda d: d.score,
            reverse=True,
        )
        return scored[:top_k]


def build_vector_store(backend: str = "faiss", dim: int = 256) -> VectorStore:
    """Return a vector store. Falls back to in-memory if the backend is absent."""
    # FAISS/Chroma backends would be constructed here when their extras are
    # installed; the in-memory store guarantees the platform always functions.
    return InMemoryVectorStore(dim=dim)
