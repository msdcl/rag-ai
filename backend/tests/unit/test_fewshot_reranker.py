"""Unit tests for dynamic few-shot selection and lexical reranking."""

from __future__ import annotations

from app.adapters.fakes import FakeEmbedder
from app.ports.vector_store import ScoredDocument
from app.rag.fewshot import EXAMPLES, FewShotExample, FewShotSelector, render_examples
from app.rag.reranker import LexicalReranker


def _doc(table: str, columns: list[str], fks: list[str] | None = None) -> ScoredDocument:
    body = f"Table: {table}\nColumns:\n" + "\n".join(f"  - {c}: TEXT" for c in columns)
    if fks:
        body += "\nForeign keys:\n" + "\n".join(f"  - {f}" for f in fks)
    return ScoredDocument(id=table, document=body, metadata={"table": table}, score=0.5)


def test_fewshot_selects_most_similar_example() -> None:
    selector = FewShotSelector(FakeEmbedder(), k=1)
    chosen = selector.select("how many orders are in each status")
    assert chosen
    # The near-identical seed example should be the top pick.
    assert "status" in chosen[0].question


def test_fewshot_respects_k_zero() -> None:
    selector = FewShotSelector(FakeEmbedder(), k=0)
    assert selector.select("anything") == []


def test_fewshot_k_bounds_result_size() -> None:
    selector = FewShotSelector(FakeEmbedder(), k=3)
    assert len(selector.select("total revenue by country")) == 3


def test_render_examples_empty_is_blank() -> None:
    assert render_examples([]) == ""
    rendered = render_examples([FewShotExample("q", "SELECT 1")])
    assert "Question: q" in rendered and "SELECT 1" in rendered


def test_seed_bank_is_nonempty() -> None:
    assert len(EXAMPLES) >= 5


def test_reranker_prefers_named_table_and_ignores_fk_targets() -> None:
    # 'shipments' names 'orders' only via an FK; 'orders' is the real match.
    orders = _doc("orders", ["id", "status", "total"])
    shipments = _doc("shipments", ["id", "carrier"], fks=["order_id -> orders.id"])
    reranker = LexicalReranker()
    ranked = reranker.rerank(
        question="orders by status", candidates=[shipments, orders], top_n=2
    )
    assert ranked[0].metadata["table"] == "orders"


def test_reranker_truncates_to_top_n() -> None:
    docs = [_doc(f"t{i}", ["a", "b"]) for i in range(5)]
    ranked = LexicalReranker().rerank(question="t1 a", candidates=docs, top_n=2)
    assert len(ranked) == 2


def test_reranker_empty_candidates() -> None:
    assert LexicalReranker().rerank(question="q", candidates=[], top_n=3) == []
