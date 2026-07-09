"""Composition root: build and wire the object graph.

This is the *only* place that knows which concrete adapters back the ports. The
rest of the app receives fully-constructed services. Two modes:

  * **live**  — OpenAI + Chroma + SQLite (the real service).
  * **offline** — deterministic fakes, for tests / eval / CI with no network.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.adapters.chroma_store import ChromaVectorStore
from app.adapters.fakes import FakeEmbedder, InMemoryVectorStore, ScriptedLLMClient
from app.adapters.openai_embed import OpenAIEmbedder
from app.adapters.openai_llm import OpenAIChatClient
from app.adapters.sqlite_engine import SqliteEngine
from app.config import Settings, get_settings
from app.db.registry import DatabaseRegistry, DatabaseSpec
from app.errors import ConfigurationError, DatabaseNotFoundError
from app.logging import get_logger
from app.observability import Metrics
from app.ports.embedder import Embedder
from app.ports.llm import LLMClient
from app.ports.sql_engine import SqlEngine
from app.ports.vector_store import VectorStore
from app.query_service import QueryService
from app.rag.cache import SemanticCache
from app.rag.fewshot import FewShotSelector
from app.rag.indexer import IndexResult, SchemaIndexer
from app.rag.reranker import LexicalReranker, Reranker
from app.rag.retriever import SchemaRetriever
from app.rag.router import ModelRouter

logger = get_logger(__name__)


@dataclass
class Container:
    """Holds the wired object graph and exposes high-level operations."""

    settings: Settings
    registry: DatabaseRegistry
    embedder: Embedder
    vector_store: VectorStore
    llm: LLMClient
    indexer: SchemaIndexer
    retriever: SchemaRetriever
    query_service: QueryService
    metrics: Metrics
    _index_ready: bool = False

    @property
    def index_ready(self) -> bool:
        return self._index_ready

    def engine_for(self, spec: DatabaseSpec) -> SqlEngine:
        """Build a read-only SQL engine for a database spec."""
        if spec.engine != "sqlite":
            raise DatabaseNotFoundError(
                f"Unsupported engine: {spec.engine!r}", details={"database": spec.name}
            )
        return SqliteEngine(
            spec.path,
            statement_timeout_ms=self.settings.sql_statement_timeout_ms,
            row_limit=self.settings.query_row_limit,
        )

    def build_index(self, *, force: bool = False) -> list[IndexResult]:
        """Index (or refresh) every registered database's schema."""
        results: list[IndexResult] = []
        for spec in self.registry.all():
            engine = self.engine_for(spec)
            results.append(
                self.indexer.index_database(database=spec.name, engine=engine, force=force)
            )
        self._index_ready = True
        return results

    @classmethod
    def build(cls, settings: Settings | None = None, *, offline: bool = False) -> Container:
        settings = settings or get_settings()
        registry = DatabaseRegistry.from_settings(settings)
        metrics = Metrics()

        embedder: Embedder
        vector_store: VectorStore
        llm: LLMClient

        if offline:
            embedder = FakeEmbedder()
            vector_store = InMemoryVectorStore()
            llm = ScriptedLLMClient()
        else:
            if not settings.openai_api_key:
                raise ConfigurationError(
                    "OPENAI_API_KEY is required to run the live service "
                    "(use offline mode for tests/eval)."
                )
            embedder = OpenAIEmbedder(
                api_key=settings.openai_api_key,
                model=settings.embedding_model,
                cache_dir=settings.data_path / "embedding_cache",
                timeout_seconds=settings.llm_timeout_seconds,
                max_retries=settings.llm_max_retries,
            )
            vector_store = ChromaVectorStore(settings.chroma_path)
            llm = OpenAIChatClient(
                api_key=settings.openai_api_key,
                model=settings.llm_model,
                timeout_seconds=settings.llm_timeout_seconds,
                max_retries=settings.llm_max_retries,
            )

        indexer = SchemaIndexer(embedder, vector_store)
        retriever = SchemaRetriever(
            embedder,
            vector_store,
            top_k=settings.retrieval_top_k,
            hybrid=settings.hybrid_search,
            rrf_k=settings.rrf_k,
        )
        reranker: Reranker | None = LexicalReranker() if settings.rerank_enabled else None
        fewshot = (
            FewShotSelector(embedder, k=settings.fewshot_k)
            if settings.dynamic_fewshot and settings.fewshot_k > 0
            else None
        )
        cache = (
            SemanticCache(embedder, threshold=settings.semantic_cache_threshold)
            if settings.semantic_cache_enabled
            else None
        )
        router = (
            ModelRouter(simple_model=settings.llm_model, complex_model=settings.llm_model_complex)
            if settings.model_routing_enabled
            else None
        )

        container = cls(
            settings=settings,
            registry=registry,
            embedder=embedder,
            vector_store=vector_store,
            llm=llm,
            indexer=indexer,
            retriever=retriever,
            query_service=None,  # type: ignore[arg-type]
            metrics=metrics,
        )
        # QueryService needs the engine factory, which lives on the container.
        container.query_service = QueryService(
            settings=settings,
            registry=registry,
            retriever=retriever,
            llm=llm,
            embedder=embedder,
            engine_factory=container.engine_for,
            metrics=metrics,
            reranker=reranker,
            fewshot=fewshot,
            cache=cache,
            router=router,
        )
        return container
