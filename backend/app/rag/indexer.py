"""Schema indexing: embed table schema documents into the vector store.

Each table becomes one vector-store document, namespaced by database. Indexing is
*incremental*: a content hash of the schema document is stored in metadata so an
unchanged table is skipped on re-index, saving embedding cost.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

from app.db.introspect import collect_categorical_samples, render_schema_document
from app.logging import get_logger
from app.ports.embedder import Embedder
from app.ports.sql_engine import SqlEngine
from app.ports.vector_store import VectorStore

logger = get_logger(__name__)


@dataclass(frozen=True)
class IndexResult:
    """Outcome of an indexing run for one database."""

    database: str
    indexed_tables: list[str]
    skipped_unchanged: list[str]
    index_version: str


def _doc_id(database: str, table: str) -> str:
    return f"{database}:{table}"


def _content_hash(document: str) -> str:
    return hashlib.sha256(document.encode()).hexdigest()[:16]


class SchemaIndexer:
    """Builds and maintains the schema vector index for a database."""

    def __init__(self, embedder: Embedder, vector_store: VectorStore) -> None:
        self._embedder = embedder
        self._store = vector_store

    def index_database(
        self,
        *,
        database: str,
        engine: SqlEngine,
        force: bool = False,
    ) -> IndexResult:
        documents: dict[str, str] = {}
        for table in engine.list_tables():
            schema = engine.get_schema(table)
            samples = collect_categorical_samples(engine, schema)
            documents[table] = render_schema_document(schema, samples)

        existing = self._existing_hashes(database) if not force else {}

        to_index = {
            table: doc
            for table, doc in documents.items()
            if existing.get(table) != _content_hash(doc)
        }
        skipped = [t for t in documents if t not in to_index]

        if to_index:
            tables = list(to_index)
            embeddings = self._embedder.embed_documents([to_index[t] for t in tables])
            self._store.upsert(
                ids=[_doc_id(database, t) for t in tables],
                embeddings=embeddings,
                documents=[to_index[t] for t in tables],
                metadatas=[
                    {
                        "database": database,
                        "table": t,
                        "content_hash": _content_hash(to_index[t]),
                    }
                    for t in tables
                ],
            )

        version = self._aggregate_version(documents)
        logger.info(
            "schema_indexed",
            database=database,
            indexed=len(to_index),
            skipped=len(skipped),
            version=version,
        )
        return IndexResult(
            database=database,
            indexed_tables=sorted(to_index),
            skipped_unchanged=sorted(skipped),
            index_version=version,
        )

    def _existing_hashes(self, database: str) -> dict[str, str]:
        """Map table -> stored content hash for change detection."""
        metadatas = self._store.get_metadatas(where={"database": database})
        return {
            meta["table"]: meta.get("content_hash", "")
            for meta in metadatas.values()
            if "table" in meta
        }

    @staticmethod
    def _aggregate_version(documents: dict[str, str]) -> str:
        joined = "\n".join(f"{t}:{_content_hash(d)}" for t, d in sorted(documents.items()))
        return hashlib.sha256(joined.encode()).hexdigest()[:12]
