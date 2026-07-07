"""Unit tests for hybrid-retrieval building blocks: BM25 + RRF."""

from __future__ import annotations

from app.rag.hybrid import bm25_scores, reciprocal_rank_fusion


def test_bm25_ranks_exact_identifier_match_highest() -> None:
    corpus = {
        "orders": "Table orders columns id customer_id status total created_at",
        "products": "Table products columns id name price category_id stock",
        "customers": "Table customers columns id name email city",
    }
    scores = bm25_scores("orders by status", corpus)
    # The table whose text contains both 'orders' and 'status' must win.
    assert scores
    assert max(scores, key=lambda i: scores[i]) == "orders"


def test_bm25_omits_documents_with_no_overlap() -> None:
    corpus = {"a": "alpha beta", "b": "gamma delta"}
    scores = bm25_scores("alpha", corpus)
    assert "a" in scores
    assert "b" not in scores  # no shared term -> omitted, not zero-scored


def test_bm25_empty_corpus() -> None:
    assert bm25_scores("anything", {}) == {}


def test_rrf_rewards_agreement_across_rankings() -> None:
    # 'x' is top of one list and second of the other; 'y' is first in only one.
    dense = ["y", "x", "z"]
    sparse = ["x", "w", "y"]
    fused = reciprocal_rank_fusion([dense, sparse], k=60)
    assert fused["x"] > fused["y"]  # agreed-upon doc beats a single #1


def test_rrf_missing_doc_is_not_penalised_only_absent() -> None:
    fused = reciprocal_rank_fusion([["a", "b"], ["a"]], k=60)
    # 'a' appears in both -> higher; 'b' only in one -> lower, but still scored.
    assert fused["a"] > fused["b"]
    assert set(fused) == {"a", "b"}


def test_rrf_rank_position_uses_one_based() -> None:
    fused = reciprocal_rank_fusion([["a", "b"]], k=60)
    assert fused["a"] == 1.0 / 61
    assert fused["b"] == 1.0 / 62
