"""API data-transfer objects (Pydantic v2).

These are the wire contracts shared with the frontend (mirrored in
``frontend/src/api/types.ts``). Keep them free of business logic.
"""

from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class Visualization(str, Enum):
    """How the frontend should render a result set."""

    AUTO = "auto"
    TABLE = "table"
    BAR = "bar"
    LINE = "line"
    PIE = "pie"
    NUMBER = "number"


class QueryRequest(BaseModel):
    """A natural-language query against a selected database."""

    database: str = Field(..., min_length=1, examples=["ecommerce"])
    question: str = Field(..., min_length=1, examples=["top 5 customers by total spend"])
    result_type: Visualization = Field(
        default=Visualization.AUTO,
        description="Preferred visualization; AUTO lets the backend choose.",
    )


class TokenUsage(BaseModel):
    """Per-request LLM/embedding cost accounting."""

    prompt_tokens: int = 0
    completion_tokens: int = 0
    embedding_tokens: int = 0
    estimated_cost_usd: float = 0.0


class RelevantTable(BaseModel):
    """A schema table retrieved by the RAG step, with its similarity score."""

    name: str
    score: float


class TraceSpan(BaseModel):
    """One timed stage of the request pipeline (observability)."""

    name: str
    duration_ms: float


class QueryResponse(BaseModel):
    """The full result of a natural-language query."""

    database: str
    question: str
    sql: str
    columns: list[str]
    rows: list[dict[str, Any]]
    row_count: int
    repair_attempts: int = 0  # agent regenerations before success (0 = first try)
    cache_hit: bool = False  # served from the semantic cache
    model_tier: str = "simple"  # routing decision: simple | complex
    visualization: Visualization
    relevant_tables: list[RelevantTable]
    usage: TokenUsage
    latency_ms: float
    trace: list[TraceSpan] = []  # per-stage timings (observability)


class DatabaseInfo(BaseModel):
    """A database that can be selected in the dropdown."""

    name: str
    description: str
    table_count: int


class IndexResponse(BaseModel):
    """Result of (re)building the schema vector index."""

    database: str
    indexed_tables: list[str]
    skipped_unchanged: list[str]
    index_version: str


class HealthResponse(BaseModel):
    """Liveness/readiness payload."""

    status: str
    version: str
    index_ready: bool
