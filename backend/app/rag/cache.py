"""Semantic cache for repeated / near-duplicate questions.

A normal cache keys on exact text, so "top 5 customers" and "5 biggest
customers" miss each other. A *semantic* cache keys on the question's embedding:
if a new question is within a cosine threshold of a previously answered one (for
the same database), we return the stored answer and skip retrieval + generation
entirely — the single biggest latency/cost win in the pipeline.

Scope: an in-process LRU-ish store keyed per database. Entries are dropped oldest
first past ``max_entries``. Reuses the same embedder as retrieval.
"""

from __future__ import annotations

import math
from collections import OrderedDict
from dataclasses import dataclass

from app.models import QueryResponse
from app.ports.embedder import Embedder


@dataclass
class _Entry:
    embedding: list[float]
    response: QueryResponse


def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a)) or 1.0
    nb = math.sqrt(sum(y * y for y in b)) or 1.0
    return dot / (na * nb)


class SemanticCache:
    """Embedding-similarity cache of question -> response, per database."""

    def __init__(self, embedder: Embedder, *, threshold: float = 0.95, max_entries: int = 256):
        self._embedder = embedder
        self._threshold = threshold
        self._max_entries = max_entries
        self._store: dict[str, OrderedDict[str, _Entry]] = {}

    def get(self, *, database: str, question: str) -> QueryResponse | None:
        entries = self._store.get(database)
        if not entries:
            return None
        query = self._embedder.embed_query(question)
        best: tuple[float, str] | None = None
        for key, entry in entries.items():
            score = _cosine(query, entry.embedding)
            if best is None or score > best[0]:
                best = (score, key)
        if best and best[0] >= self._threshold:
            entries.move_to_end(best[1])  # mark as recently used
            return entries[best[1]].response
        return None

    def put(self, *, database: str, question: str, response: QueryResponse) -> None:
        entries = self._store.setdefault(database, OrderedDict())
        embedding = self._embedder.embed_query(question)
        entries[question] = _Entry(embedding=embedding, response=response)
        entries.move_to_end(question)
        while len(entries) > self._max_entries:
            entries.popitem(last=False)  # evict least-recently-used
