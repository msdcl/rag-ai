"""Unit tests for schema indexing and retrieval using the in-memory fakes."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.adapters.fakes import FakeEmbedder, InMemoryVectorStore
from app.adapters.sqlite_engine import SqliteEngine
from app.errors import IndexNotReadyError
from app.rag.indexer import SchemaIndexer
from app.rag.retriever import SchemaRetriever


@pytest.fixture()
def engine(seeded_db: Path) -> SqliteEngine:
    return SqliteEngine(seeded_db, statement_timeout_ms=5000, row_limit=500)


def test_index_then_skip_unchanged(engine: SqliteEngine) -> None:
    store = InMemoryVectorStore()
    indexer = SchemaIndexer(FakeEmbedder(), store)

    first = indexer.index_database(database="ecommerce", engine=engine)
    assert first.indexed_tables  # everything indexed on first pass
    assert not first.skipped_unchanged

    second = indexer.index_database(database="ecommerce", engine=engine)
    assert not second.indexed_tables  # nothing changed
    assert second.skipped_unchanged
    assert first.index_version == second.index_version


def test_retriever_requires_index() -> None:
    retriever = SchemaRetriever(FakeEmbedder(), InMemoryVectorStore(), top_k=3)
    with pytest.raises(IndexNotReadyError):
        retriever.retrieve(database="ecommerce", question="anything")


def test_retrieval_ranks_relevant_table_first(engine: SqliteEngine) -> None:
    store = InMemoryVectorStore()
    embedder = FakeEmbedder()
    SchemaIndexer(embedder, store).index_database(database="ecommerce", engine=engine)
    retriever = SchemaRetriever(embedder, store, top_k=6)

    results = retriever.retrieve(
        database="ecommerce", question="list product price and stock by category"
    )
    names = [doc.metadata["table"] for doc in results]
    assert "products" in names[:3]
