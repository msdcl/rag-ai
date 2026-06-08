"""Schema retrieval: the core RAG step.

Embeds the user's question and performs a similarity search over the indexed
schema documents, scoped to the selected database, returning the most relevant
tables to ground SQL generation.
"""

from __future__ import annotations

from app.errors import IndexNotReadyError
from app.ports.embedder import Embedder
from app.ports.vector_store import ScoredDocument, VectorStore


class SchemaRetriever:
    """Retrieves the most relevant table schemas for a natural-language question."""

    def __init__(self, embedder: Embedder, vector_store: VectorStore, *, top_k: int = 5) -> None:
        self._embedder = embedder
        self._store = vector_store
        self._top_k = top_k

    def retrieve(self, *, database: str, question: str) -> list[ScoredDocument]:
        if self._store.count(where={"database": database}) == 0:
            raise IndexNotReadyError(
                "The schema index for this database has not been built yet.",
                details={"database": database},
            )
        embedding = self._embedder.embed_query(question)
        return self._store.query(
            embedding=embedding,
            top_k=self._top_k,
            where={"database": database},
        )
