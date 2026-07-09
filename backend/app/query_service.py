"""Application service orchestrating the end-to-end query pipeline.

retrieve schemas -> generate SQL -> validate/secure -> execute -> visualize,
assembling a :class:`QueryResponse` with full cost/latency accounting. This is
the single place the steps are composed; everything it depends on is injected.
"""

from __future__ import annotations

import time
from typing import Callable

from app.config import Settings
from app.db.registry import DatabaseRegistry, DatabaseSpec
from app.errors import AppError, UnsafeQueryError
from app.logging import get_logger
from app.models import QueryRequest, QueryResponse, RelevantTable, TokenUsage
from app.observability import Metrics, estimate_cost_usd
from app.ports.embedder import Embedder
from app.ports.llm import LLMClient
from app.ports.sql_engine import SqlEngine
from app.rag import agent
from app.rag.fewshot import FewShotSelector
from app.rag.reranker import Reranker
from app.rag.retriever import SchemaRetriever
from app.rag.visualizer import choose_visualization
from app.security import audit
from app.security.pii import mask_rows

logger = get_logger(__name__)

# Builds a read-only SqlEngine for a given database spec; supplied by the container.
EngineFactory = Callable[[DatabaseSpec], SqlEngine]


class QueryService:
    """Coordinates retrieval, generation, validation, execution and visualization."""

    def __init__(
        self,
        *,
        settings: Settings,
        registry: DatabaseRegistry,
        retriever: SchemaRetriever,
        llm: LLMClient,
        embedder: Embedder,
        engine_factory: EngineFactory,
        metrics: Metrics,
        reranker: Reranker | None = None,
        fewshot: FewShotSelector | None = None,
    ) -> None:
        self._settings = settings
        self._registry = registry
        self._retriever = retriever
        self._llm = llm
        self._embedder = embedder
        self._engine_factory = engine_factory
        self._metrics = metrics
        self._reranker = reranker
        self._fewshot = fewshot

    def run(self, request: QueryRequest) -> QueryResponse:
        started = time.monotonic()
        embed_tokens_before = self._embedder.consumed_tokens
        failed = False
        usage = TokenUsage()
        try:
            spec = self._registry.get(request.database)
            engine: SqlEngine = self._engine_factory(spec)

            # 1. Retrieve relevant schemas (RAG) — a wide candidate set.
            schemas = self._retriever.retrieve(database=request.database, question=request.question)

            # 1b. Rerank the candidates down to a tight set for the prompt.
            if self._reranker is not None:
                schemas = self._reranker.rerank(
                    question=request.question,
                    candidates=schemas,
                    top_n=self._settings.rerank_top_n,
                )

            # 1c. Select similar (question, SQL) examples (dynamic few-shot).
            examples = self._fewshot.select(request.question) if self._fewshot is not None else []

            # 2. Agent: generate -> validate -> execute, repairing on error, with
            #    optional self-consistency. Validation + read-only engine still
            #    enforce safety on every attempt (defence in depth).
            outcome = agent.run_agent(
                self._llm,
                engine,
                question=request.question,
                schemas=schemas,
                dialect=engine.dialect,
                examples=examples,
                row_limit=self._settings.query_row_limit,
                max_repairs=self._settings.agent_max_repairs,
                consistency_n=self._settings.self_consistency_n,
                max_full_scans=(
                    self._settings.cost_guard_max_scans
                    if self._settings.cost_guard_enabled
                    else None
                ),
            )
            result = outcome.result

            # 3. Mask PII in the result set (defence in depth).
            rows = result.rows
            masked_columns: list[str] = []
            if self._settings.pii_masking:
                rows, masked_columns = mask_rows(result.columns, result.rows)

            # 4. Choose visualization.
            visualization = choose_visualization(result, requested=request.result_type)

            audit.record(
                database=request.database,
                question=request.question,
                sql=outcome.sql,
                status="ok",
                row_count=result.row_count,
                repair_attempts=outcome.repair_attempts,
                masked_columns=masked_columns,
            )

            usage = self._build_usage(
                prompt_tokens=outcome.prompt_tokens,
                completion_tokens=outcome.completion_tokens,
                embedding_tokens=self._embedder.consumed_tokens - embed_tokens_before,
            )
            latency_ms = (time.monotonic() - started) * 1000.0

            return QueryResponse(
                database=request.database,
                question=request.question,
                sql=outcome.sql,
                columns=result.columns,
                rows=rows,
                row_count=result.row_count,
                repair_attempts=outcome.repair_attempts,
                visualization=visualization,
                relevant_tables=[
                    RelevantTable(name=doc.metadata.get("table", doc.id), score=doc.score)
                    for doc in schemas
                ],
                usage=usage,
                latency_ms=round(latency_ms, 2),
            )
        except AppError as exc:
            failed = True
            # A blocked/failed query is audited too — the security trail must
            # capture what was refused, not only what ran.
            status = "blocked" if isinstance(exc, UnsafeQueryError) else "error"
            audit.record(
                database=request.database,
                question=request.question,
                sql=None,
                status=status,
                reason=exc.message,
            )
            raise
        except Exception:
            failed = True
            raise
        finally:
            latency_ms = (time.monotonic() - started) * 1000.0
            self._metrics.record_query(usage=usage, latency_ms=latency_ms, failed=failed)

    def _build_usage(
        self, *, prompt_tokens: int, completion_tokens: int, embedding_tokens: int
    ) -> TokenUsage:
        cost = estimate_cost_usd(
            llm_model=self._settings.llm_model,
            embedding_model=self._settings.embedding_model,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            embedding_tokens=embedding_tokens,
        )
        return TokenUsage(
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            embedding_tokens=embedding_tokens,
            estimated_cost_usd=cost,
        )
