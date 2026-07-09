"""Hybrid retrieval building blocks: BM25 keyword scoring + rank fusion.

Vector search alone is fuzzy on *exact identifiers* (a column literally named
``status``); keyword search alone misses *semantics* ("spend" vs ``total``).
Hybrid search runs both and fuses them. We fuse with **Reciprocal Rank Fusion**,
which combines *rank positions* rather than raw scores — so we never have to
normalise cosine similarity against unbounded BM25 scores.

Both functions here are pure and deterministic, so they're unit-testable in
isolation from the vector store, the LLM, and the network.
"""

from __future__ import annotations

import math
import re
from collections import defaultdict

_TOKEN_RE = re.compile(r"[a-z0-9]+")


def _stem(token: str) -> str:
    """Naive plural stemmer so 'orders'~'order' and 'categories'~'category'.

    Not linguistically complete — just enough to stop trivial singular/plural
    mismatches from breaking keyword matching between a question and a schema.
    """
    if len(token) > 4 and token.endswith("ies"):
        return token[:-3] + "y"
    if len(token) > 3 and token.endswith("s") and not token.endswith("ss"):
        return token[:-1]
    return token


# Okapi BM25 free parameters (standard defaults).
_BM25_K1 = 1.5
_BM25_B = 0.75

# RRF damping constant; 60 is the value from the original Cormack et al. paper.
_RRF_K = 60


def tokenize(text: str) -> list[str]:
    return [_stem(t) for t in _TOKEN_RE.findall(text.lower())]


def bm25_scores(query: str, corpus: dict[str, str]) -> dict[str, float]:
    """Okapi BM25 relevance of each ``corpus`` document to ``query``.

    ``corpus`` maps doc id -> document text. Returns doc id -> score for the
    documents that share at least one term with the query (others score 0 and
    are omitted, so the caller can build a clean keyword ranking).
    """
    if not corpus:
        return {}

    doc_tokens = {doc_id: tokenize(text) for doc_id, text in corpus.items()}
    doc_len = {doc_id: len(toks) for doc_id, toks in doc_tokens.items()}
    n_docs = len(doc_tokens)
    avgdl = (sum(doc_len.values()) / n_docs) or 1.0

    # Document frequency per term.
    df: dict[str, int] = defaultdict(int)
    for toks in doc_tokens.values():
        for term in set(toks):
            df[term] += 1

    scores: dict[str, float] = {}
    query_terms = set(tokenize(query))
    for doc_id, toks in doc_tokens.items():
        if not toks:
            continue
        freqs: dict[str, int] = defaultdict(int)
        for t in toks:
            freqs[t] += 1
        score = 0.0
        for term in query_terms:
            f = freqs.get(term, 0)
            if f == 0:
                continue
            idf = math.log(1 + (n_docs - df[term] + 0.5) / (df[term] + 0.5))
            denom = f + _BM25_K1 * (1 - _BM25_B + _BM25_B * doc_len[doc_id] / avgdl)
            score += idf * (f * (_BM25_K1 + 1)) / denom
        if score > 0:
            scores[doc_id] = score
    return scores


def reciprocal_rank_fusion(rankings: list[list[str]], *, k: int = _RRF_K) -> dict[str, float]:
    """Fuse several ranked id lists into one score map via RRF.

    Each ``ranking`` is an ordered list of doc ids (best first). A doc's fused
    score is ``sum(1 / (k + rank))`` over the rankings it appears in (rank is
    1-based). Missing from a ranking simply contributes nothing — no penalty,
    no normalisation.
    """
    fused: dict[str, float] = defaultdict(float)
    for ranking in rankings:
        for rank, doc_id in enumerate(ranking, start=1):
            fused[doc_id] += 1.0 / (k + rank)
    return dict(fused)
