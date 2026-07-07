"""Port: vector store for schema documents."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable


@dataclass(frozen=True)
class ScoredDocument:
    """A retrieved document with its similarity score and metadata."""

    id: str
    document: str
    metadata: dict[str, str]
    score: float


@runtime_checkable
class VectorStore(Protocol):
    """Persists embedded schema documents and serves similarity queries.

    Documents are namespaced by ``database`` so multiple databases can share a
    single store without cross-talk.
    """

    def upsert(
        self,
        *,
        ids: list[str],
        embeddings: list[list[float]],
        documents: list[str],
        metadatas: list[dict[str, str]],
    ) -> None:
        """Insert or replace documents by id."""
        ...

    def query(
        self,
        *,
        embedding: list[float],
        top_k: int,
        where: dict[str, str] | None = None,
    ) -> list[ScoredDocument]:
        """Return the ``top_k`` most similar documents, optionally filtered."""
        ...

    def get_ids(self, *, where: dict[str, str] | None = None) -> set[str]:
        """Return the set of stored ids (optionally filtered) for change detection."""
        ...

    def list_documents(self, *, where: dict[str, str] | None = None) -> list[ScoredDocument]:
        """Return every stored document (optionally filtered), text and metadata.

        Used by hybrid retrieval to run a keyword pass over the full corpus for a
        database. The ``score`` field is unused here and set to 0.0.
        """
        ...

    def get_metadatas(self, *, where: dict[str, str] | None = None) -> dict[str, dict[str, str]]:
        """Return stored metadata keyed by id (optionally filtered).

        Used by the indexer to detect unchanged schemas via a stored content hash.
        """
        ...

    def count(self, *, where: dict[str, str] | None = None) -> int:
        """Number of stored documents (optionally filtered)."""
        ...
