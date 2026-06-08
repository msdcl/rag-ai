"""Port: text embedder."""

from __future__ import annotations

from typing import Protocol, runtime_checkable


@runtime_checkable
class Embedder(Protocol):
    """Turns text into dense vectors and reports tokens consumed."""

    model: str

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Embed a batch of documents (used at index time)."""
        ...

    def embed_query(self, text: str) -> list[float]:
        """Embed a single query string (used at retrieval time)."""
        ...

    @property
    def consumed_tokens(self) -> int:
        """Total embedding tokens consumed since construction (best-effort)."""
        ...
