"""Schema retrieval: the core RAG step (hybrid: vector + keyword).

Embeds the user's question and runs a **dense** similarity search over the
indexed schema documents; independently runs a **sparse** BM25 keyword search
over the same corpus; then fuses the two rankings with Reciprocal Rank Fusion.
Dense catches semantics ("spend" -> the orders table), sparse catches exact
identifiers (a column literally named "status"). Retrieval is scoped to the
selected database. Falls back to pure vector search when ``hybrid`` is off.
"""

from __future__ import annotations

from app.errors import IndexNotReadyError
from app.ports.embedder import Embedder
from app.ports.vector_store import ScoredDocument, VectorStore
from app.rag.hybrid import bm25_scores, reciprocal_rank_fusion


class SchemaRetriever:
    """Retrieves the most relevant table schemas for a natural-language question."""

    def __init__(
        self,
        embedder: Embedder,
        vector_store: VectorStore,
        *,
        top_k: int = 5,
        hybrid: bool = True,
        rrf_k: int = 60,
    ) -> None:
        self._embedder = embedder
        self._store = vector_store
        self._top_k = top_k
        self._hybrid = hybrid
        self._rrf_k = rrf_k

    def retrieve(self, *, database: str, question: str) -> list[ScoredDocument]:
        where = {"database": database}
        if self._store.count(where=where) == 0:
            raise IndexNotReadyError(
                "The schema index for this database has not been built yet.",
                details={"database": database},
            )

        embedding = self._embedder.embed_query(question)

        if not self._hybrid:
            return self._store.query(embedding=embedding, top_k=self._top_k, where=where)

        # Full corpus for this database (schema docs are few per DB), so the
        # keyword pass can see tables the vector pass ranked low.
        corpus = self._store.list_documents(where=where)
        by_id = {doc.id: doc for doc in corpus}

        # Dense ranking: over-fetch so fusion has candidates beyond top_k.
        dense = self._store.query(embedding=embedding, top_k=len(corpus), where=where)
        dense_ranking = [doc.id for doc in dense]

        # Sparse ranking: BM25 over the schema text, best first.
        sparse_scores = bm25_scores(question, {doc.id: doc.document for doc in corpus})
        sparse_ranking = sorted(sparse_scores, key=lambda i: sparse_scores[i], reverse=True)

        fused = reciprocal_rank_fusion([dense_ranking, sparse_ranking], k=self._rrf_k)
        ordered_ids = sorted(fused, key=lambda i: fused[i], reverse=True)[: self._top_k]

        # Re-attach document/metadata; expose the fused score for observability.
        return [
            ScoredDocument(
                id=doc_id,
                document=by_id[doc_id].document,
                metadata=by_id[doc_id].metadata,
                score=round(fused[doc_id], 6),
            )
            for doc_id in ordered_ids
            if doc_id in by_id
        ]
