"""Deterministic in-process fakes for the ports.

Shipped with the package (not just tests) so the eval harness and CI can run the
full pipeline offline, with zero network calls and reproducible results.
"""

from __future__ import annotations

import hashlib
import math
import re

from app.ports.llm import ChatResult
from app.ports.vector_store import ScoredDocument

_EMBED_DIM = 64
_TOKEN_RE = re.compile(r"[a-z0-9]+")


def _tokenize(text: str) -> list[str]:
    return _TOKEN_RE.findall(text.lower())


class FakeEmbedder:
    """Hashing bag-of-words embedder.

    Maps tokens into a fixed-dimension vector via feature hashing and L2
    normalises. Similar texts (overlapping vocabulary) get similar vectors, which
    is enough for deterministic retrieval tests without any model.
    """

    model = "fake-embedding"

    def __init__(self, dim: int = _EMBED_DIM) -> None:
        self._dim = dim
        self._consumed_tokens = 0

    @property
    def consumed_tokens(self) -> int:
        return self._consumed_tokens

    def _embed(self, text: str) -> list[float]:
        vector = [0.0] * self._dim
        tokens = _tokenize(text)
        self._consumed_tokens += len(tokens)
        for token in tokens:
            digest = hashlib.md5(token.encode()).digest()
            bucket = digest[0] % self._dim
            sign = 1.0 if digest[1] % 2 == 0 else -1.0
            vector[bucket] += sign
        norm = math.sqrt(sum(v * v for v in vector)) or 1.0
        return [v / norm for v in vector]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._embed(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._embed(text)


class InMemoryVectorStore:
    """Brute-force cosine vector store backed by a dict."""

    def __init__(self) -> None:
        self._docs: dict[str, tuple[list[float], str, dict[str, str]]] = {}

    def upsert(
        self,
        *,
        ids: list[str],
        embeddings: list[list[float]],
        documents: list[str],
        metadatas: list[dict[str, str]],
    ) -> None:
        for doc_id, emb, doc, meta in zip(ids, embeddings, documents, metadatas):
            self._docs[doc_id] = (emb, doc, meta)

    @staticmethod
    def _cosine(a: list[float], b: list[float]) -> float:
        dot = sum(x * y for x, y in zip(a, b))
        na = math.sqrt(sum(x * x for x in a)) or 1.0
        nb = math.sqrt(sum(y * y for y in b)) or 1.0
        return dot / (na * nb)

    @staticmethod
    def _matches(meta: dict[str, str], where: dict[str, str] | None) -> bool:
        return where is None or all(meta.get(k) == v for k, v in where.items())

    def query(
        self,
        *,
        embedding: list[float],
        top_k: int,
        where: dict[str, str] | None = None,
    ) -> list[ScoredDocument]:
        scored = [
            ScoredDocument(
                id=doc_id,
                document=doc,
                metadata=meta,
                score=round(max(0.0, self._cosine(embedding, emb)), 4),
            )
            for doc_id, (emb, doc, meta) in self._docs.items()
            if self._matches(meta, where)
        ]
        scored.sort(key=lambda d: d.score, reverse=True)
        return scored[:top_k]

    def get_ids(self, *, where: dict[str, str] | None = None) -> set[str]:
        return {doc_id for doc_id, (_, _, meta) in self._docs.items() if self._matches(meta, where)}

    def list_documents(self, *, where: dict[str, str] | None = None) -> list[ScoredDocument]:
        return [
            ScoredDocument(id=doc_id, document=doc, metadata=meta, score=0.0)
            for doc_id, (_, doc, meta) in self._docs.items()
            if self._matches(meta, where)
        ]

    def get_metadatas(self, *, where: dict[str, str] | None = None) -> dict[str, dict[str, str]]:
        return {
            doc_id: dict(meta)
            for doc_id, (_, _, meta) in self._docs.items()
            if self._matches(meta, where)
        }

    def count(self, *, where: dict[str, str] | None = None) -> int:
        return len(self.get_ids(where=where))


class ScriptedLLMClient:
    """LLM fake that returns canned SQL based on regex rules.

    Rules are evaluated in order; the first whose pattern matches the user prompt
    wins. Falls back to ``default_sql``. Useful for deterministic eval/tests of
    everything *around* generation (validation, execution, visualization).
    """

    model = "scripted-llm"

    def __init__(
        self,
        rules: list[tuple[str, str]] | None = None,
        *,
        default_sql: str = "SELECT 1 AS value",
    ) -> None:
        self._rules = [(re.compile(pat, re.IGNORECASE), sql) for pat, sql in (rules or [])]
        self._default_sql = default_sql

    def complete(
        self, *, system: str, user: str, temperature: float = 0.0, model: str | None = None
    ) -> ChatResult:
        # Match against the question only, not the surrounding schema text (which
        # would otherwise spuriously match column names like "status").
        # ``temperature``/``model`` are accepted for interface parity but ignored.
        question = self._extract_question(user)
        for pattern, sql in self._rules:
            if pattern.search(question):
                return ChatResult(text=sql, prompt_tokens=len(user) // 4, completion_tokens=8)
        return ChatResult(text=self._default_sql, prompt_tokens=len(user) // 4, completion_tokens=8)

    @staticmethod
    def _extract_question(user: str) -> str:
        # The prompt may contain few-shot "Question:/SQL:" example pairs before the
        # real question, so take the LAST "Question:" block, not the first.
        matches = re.findall(r"Question:\s*(.+?)\s*(?:\nSQL:|$)", user, re.IGNORECASE | re.DOTALL)
        return matches[-1].strip() if matches else user
