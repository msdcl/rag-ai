"""Reranking: retrieve wide, then narrow with a sharper relevance signal.

First-stage retrieval (vector + BM25 fusion) favours recall — it casts a wide
net so the right table is *somewhere* in the candidate set. But dumping 10 tables
into the prompt wastes context and invites wrong joins. A reranker re-scores the
candidates with a finer signal and keeps only the best ``top_n`` for generation.

Production systems use a cross-encoder model here (e.g. ``bge-reranker``). We ship
a dependency-free ``LexicalReranker`` that scores a table by how directly the
question names it and its columns — while *ignoring foreign-key lines*, which are
the noise that dilutes first-stage keyword scores on a wide schema. Both satisfy
the same ``Reranker`` protocol, so a cross-encoder can drop in unchanged.
"""

from __future__ import annotations

import re
from typing import Protocol, runtime_checkable

from app.ports.vector_store import ScoredDocument
from app.rag.hybrid import tokenize


def _tokens(text: str) -> set[str]:
    return set(tokenize(text))


@runtime_checkable
class Reranker(Protocol):
    """Re-orders retrieved candidates and truncates to ``top_n``."""

    def rerank(
        self, *, question: str, candidates: list[ScoredDocument], top_n: int
    ) -> list[ScoredDocument]:
        ...


class LexicalReranker:
    """Rerank by direct name overlap between the question and each table.

    Signal (per candidate): a strong boost when the table name is named in the
    question, plus the fraction of the table's own column names that appear in
    the question. Foreign-key reference lines are deliberately excluded so a
    table doesn't rank highly merely for *pointing at* a mentioned table.
    """

    _TABLE_RE = re.compile(r"^Table:\s*(.+)$", re.MULTILINE)
    _COLUMN_RE = re.compile(r"^\s+-\s+([a-zA-Z0-9_]+):", re.MULTILINE)

    def __init__(self, *, name_weight: float = 2.0, first_stage_weight: float = 1.0) -> None:
        self._name_weight = name_weight
        self._first_stage_weight = first_stage_weight

    def _score(self, question_tokens: set[str], document: str) -> float:
        # Split off the "Foreign keys:" section so FK targets don't count.
        body = document.split("Foreign keys:", 1)[0]
        table_match = self._TABLE_RE.search(document)
        table_name = table_match.group(1).strip() if table_match else ""
        table_tokens = _tokens(table_name)

        score = 0.0
        if table_tokens and table_tokens <= question_tokens:
            score += self._name_weight
        else:
            score += self._name_weight * len(table_tokens & question_tokens) / (
                len(table_tokens) or 1
            )

        columns = self._COLUMN_RE.findall(body)
        col_tokens: set[str] = set()
        for col in columns:
            col_tokens |= _tokens(col)
        if col_tokens:
            score += len(col_tokens & question_tokens) / len(col_tokens)
        return score

    def rerank(
        self, *, question: str, candidates: list[ScoredDocument], top_n: int
    ) -> list[ScoredDocument]:
        if not candidates:
            return []
        q = _tokens(question)
        n = len(candidates)

        # Blend the lexical name signal with the first-stage rank as a prior, so a
        # semantically-relevant table that isn't literally named (e.g. "orders"
        # for "total spend") isn't dropped in favour of lexical false-positives.
        # Candidates arrive in first-stage order, so position encodes that rank.
        def blended(index: int, doc: ScoredDocument) -> float:
            first_stage = (n - index) / n  # 1.0 for the top candidate, ->0 at the tail
            return self._score(q, doc.document) + self._first_stage_weight * first_stage

        ranked = sorted(
            enumerate(candidates), key=lambda pair: blended(pair[0], pair[1]), reverse=True
        )
        return [doc for _, doc in ranked][:top_n]
