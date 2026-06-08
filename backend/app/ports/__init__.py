"""Ports: abstract interfaces (Protocols) that domain code depends on.

Concrete implementations live in ``app.adapters``. Depending on these Protocols
rather than vendor SDKs is what keeps the domain testable (swap in fakes) and
the system extensible (swap OpenAI/Chroma/SQLite without touching business logic).
"""

from app.ports.embedder import Embedder
from app.ports.llm import ChatResult, LLMClient
from app.ports.sql_engine import QueryResult, SqlEngine, TableSchema
from app.ports.vector_store import ScoredDocument, VectorStore

__all__ = [
    "ChatResult",
    "Embedder",
    "LLMClient",
    "QueryResult",
    "ScoredDocument",
    "SqlEngine",
    "TableSchema",
    "VectorStore",
]
