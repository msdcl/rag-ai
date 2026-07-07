"""ChromaDB implementation of the :class:`VectorStore` port.

Uses a single persistent collection with cosine space. Documents are namespaced
by a ``database`` metadata field so several databases coexist in one collection.
Embeddings are supplied by the caller (we never let Chroma embed implicitly),
keeping the embedding provider behind our own port.
"""

from __future__ import annotations

from pathlib import Path

import chromadb
from chromadb.config import Settings as ChromaSettings

from app.ports.vector_store import ScoredDocument

_COLLECTION = "schema_documents"


class ChromaVectorStore:
    """Persistent vector store for schema documents."""

    def __init__(self, persist_dir: Path) -> None:
        persist_dir.mkdir(parents=True, exist_ok=True)
        self._client = chromadb.PersistentClient(
            path=str(persist_dir),
            settings=ChromaSettings(anonymized_telemetry=False, allow_reset=True),
        )
        self._collection = self._client.get_or_create_collection(
            name=_COLLECTION,
            metadata={"hnsw:space": "cosine"},
        )

    def upsert(
        self,
        *,
        ids: list[str],
        embeddings: list[list[float]],
        documents: list[str],
        metadatas: list[dict[str, str]],
    ) -> None:
        if not ids:
            return
        self._collection.upsert(
            ids=ids,
            embeddings=embeddings,  # type: ignore[arg-type]
            documents=documents,
            metadatas=metadatas,  # type: ignore[arg-type]
        )

    def query(
        self,
        *,
        embedding: list[float],
        top_k: int,
        where: dict[str, str] | None = None,
    ) -> list[ScoredDocument]:
        result = self._collection.query(
            query_embeddings=[embedding],  # type: ignore[arg-type]
            n_results=top_k,
            where=where,  # type: ignore[arg-type]
            include=["documents", "metadatas", "distances"],
        )
        ids = (result.get("ids") or [[]])[0]
        documents = (result.get("documents") or [[]])[0]
        metadatas = (result.get("metadatas") or [[]])[0]
        distances = (result.get("distances") or [[]])[0]

        scored: list[ScoredDocument] = []
        for doc_id, document, metadata, distance in zip(ids, documents, metadatas, distances):
            # Cosine distance -> similarity in [0, 1] (clamped).
            similarity = max(0.0, 1.0 - float(distance))
            scored.append(
                ScoredDocument(
                    id=str(doc_id),
                    document=str(document or ""),
                    metadata={str(k): str(v) for k, v in dict(metadata or {}).items()},
                    score=round(similarity, 4),
                )
            )
        return scored

    def get_ids(self, *, where: dict[str, str] | None = None) -> set[str]:
        result = self._collection.get(where=where, include=[])  # type: ignore[arg-type]
        return set(result.get("ids") or [])

    def list_documents(self, *, where: dict[str, str] | None = None) -> list[ScoredDocument]:
        result = self._collection.get(
            where=where,  # type: ignore[arg-type]
            include=["documents", "metadatas"],
        )
        ids = result.get("ids") or []
        documents = result.get("documents") or []
        metadatas = result.get("metadatas") or []
        return [
            ScoredDocument(
                id=str(doc_id),
                document=str(document or ""),
                metadata={str(k): str(v) for k, v in dict(metadata or {}).items()},
                score=0.0,
            )
            for doc_id, document, metadata in zip(ids, documents, metadatas)
        ]

    def get_metadatas(self, *, where: dict[str, str] | None = None) -> dict[str, dict[str, str]]:
        result = self._collection.get(where=where, include=["metadatas"])  # type: ignore[arg-type]
        ids = result.get("ids") or []
        metadatas = result.get("metadatas") or []
        return {
            str(doc_id): {str(k): str(v) for k, v in dict(meta or {}).items()}
            for doc_id, meta in zip(ids, metadatas)
        }

    def count(self, *, where: dict[str, str] | None = None) -> int:
        if where is None:
            return int(self._collection.count())
        result = self._collection.get(where=where, include=[])  # type: ignore[arg-type]
        return len(result.get("ids") or [])
