"""Application configuration.

All runtime configuration is centralised here and validated at startup via
``pydantic-settings``. The service *fails fast* on missing/invalid values rather
than discovering them deep inside a request handler.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# backend/ root (this file lives at backend/app/config.py)
BACKEND_ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Strongly-typed application settings sourced from environment / ``.env``."""

    model_config = SettingsConfigDict(
        env_file=str(BACKEND_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # --- OpenAI ---
    # Optional so the app can boot in offline/test mode; required only when the
    # live OpenAI adapters are actually constructed (validated in the container).
    openai_api_key: str | None = Field(default=None)
    llm_model: str = "gpt-4o-mini"  # default / "simple" tier
    llm_model_complex: str = "gpt-4o"  # escalation tier for hard questions
    embedding_model: str = "text-embedding-3-small"

    # --- Server ---
    host: str = "0.0.0.0"
    port: int = 8000
    cors_origins: str = "http://localhost:5173"

    # --- RAG / retrieval ---
    # Candidate pool for first-stage retrieval on the wide (~30-table) schema.
    # FK references and shared *_id columns spread query terms across tables, so
    # a wide pool is needed for recall; the reranker then trims it to
    # rerank_top_n for the prompt ("retrieve wide, rerank narrow").
    retrieval_top_k: int = Field(default=15, ge=1, le=25)
    hybrid_search: bool = True  # fuse vector + BM25 keyword retrieval (RRF)
    rrf_k: int = Field(default=60, ge=1, le=1000)  # Reciprocal Rank Fusion damping
    rerank_enabled: bool = True  # rerank the candidate set down to rerank_top_n
    rerank_top_n: int = Field(default=6, ge=1, le=25)  # tables kept for the prompt
    dynamic_fewshot: bool = True  # inject similar (question, SQL) examples
    fewshot_k: int = Field(default=3, ge=0, le=10)  # number of examples to inject

    # --- Agent (self-correcting loop) ---
    agent_max_repairs: int = Field(default=2, ge=0, le=5)  # error-driven regenerations
    self_consistency_n: int = Field(default=1, ge=1, le=5)  # candidates to vote on (1 = off)

    # --- Safety (v0.5) ---
    pii_masking: bool = True  # mask sensitive columns in results
    cost_guard_enabled: bool = True  # reject over-expensive plans (cartesian blow-ups)
    cost_guard_max_scans: int = Field(default=4, ge=1, le=20)  # allowed full-table scans

    # --- Observability & cost (v0.6) ---
    semantic_cache_enabled: bool = True  # reuse answers for near-duplicate questions
    semantic_cache_threshold: float = Field(default=0.95, ge=0.0, le=1.0)
    model_routing_enabled: bool = True  # escalate only complex questions to the strong model

    # --- Safety / limits ---
    max_question_chars: int = Field(default=1000, ge=1, le=10_000)
    query_row_limit: int = Field(default=500, ge=1, le=10_000)
    sql_statement_timeout_ms: int = Field(default=5000, ge=100, le=60_000)
    llm_timeout_seconds: float = Field(default=30.0, gt=0)
    llm_max_retries: int = Field(default=3, ge=0, le=10)

    # --- Storage ---
    data_dir: str = "data"

    # --- Logging ---
    log_level: str = "INFO"
    log_json: bool = True

    @field_validator("log_level")
    @classmethod
    def _validate_log_level(cls, value: str) -> str:
        allowed = {"CRITICAL", "ERROR", "WARNING", "INFO", "DEBUG"}
        upper = value.upper()
        if upper not in allowed:
            raise ValueError(f"log_level must be one of {sorted(allowed)}")
        return upper

    @property
    def cors_origin_list(self) -> list[str]:
        """CORS origins parsed from the comma-separated env value."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def data_path(self) -> Path:
        """Absolute path to the data directory (created on demand by callers)."""
        path = Path(self.data_dir)
        return path if path.is_absolute() else BACKEND_ROOT / path

    @property
    def sqlite_path(self) -> Path:
        """Filesystem location of the sample ecommerce SQLite database."""
        return self.data_path / "ecommerce.db"

    @property
    def chroma_path(self) -> Path:
        """Persistence directory for the Chroma vector store."""
        return self.data_path / "chroma"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the process-wide settings singleton (cached)."""
    return Settings()
