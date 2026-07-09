"""Unit tests for v0.6: semantic cache, model routing, and tracing."""

from __future__ import annotations

from app.adapters.fakes import FakeEmbedder
from app.models import QueryResponse, TokenUsage, Visualization
from app.observability import Trace
from app.rag.cache import SemanticCache
from app.rag.router import COMPLEX, SIMPLE, ModelRouter, classify


def _response(question: str) -> QueryResponse:
    return QueryResponse(
        database="ecommerce",
        question=question,
        sql="SELECT 1",
        columns=["n"],
        rows=[{"n": 1}],
        row_count=1,
        visualization=Visualization.NUMBER,
        relevant_tables=[],
        usage=TokenUsage(),
        latency_ms=1.0,
    )


def test_cache_hit_on_identical_question() -> None:
    cache = SemanticCache(FakeEmbedder(), threshold=0.9)
    cache.put(database="ecommerce", question="how many orders", response=_response("q"))
    assert cache.get(database="ecommerce", question="how many orders") is not None


def test_cache_miss_on_unrelated_question() -> None:
    cache = SemanticCache(FakeEmbedder(), threshold=0.99)
    cache.put(database="ecommerce", question="how many orders", response=_response("q"))
    assert cache.get(database="ecommerce", question="list product images by colour") is None


def test_cache_is_scoped_per_database() -> None:
    cache = SemanticCache(FakeEmbedder(), threshold=0.5)
    cache.put(database="db_a", question="how many orders", response=_response("q"))
    assert cache.get(database="db_b", question="how many orders") is None


def test_cache_evicts_past_capacity() -> None:
    cache = SemanticCache(FakeEmbedder(), threshold=0.99, max_entries=2)
    for i in range(3):
        cache.put(database="ecommerce", question=f"question number {i}", response=_response("q"))
    # First inserted should have been evicted (LRU).
    assert cache.get(database="ecommerce", question="question number 0") is None


def test_router_classifies_simple_vs_complex() -> None:
    assert classify("how many customers") == SIMPLE
    assert classify("average revenue per category by month over time") == COMPLEX


def test_router_picks_model_by_tier() -> None:
    router = ModelRouter(simple_model="mini", complex_model="big")
    assert router.route("how many customers") == (SIMPLE, "mini")
    tier, model = router.route("total revenue by country and by brand over time")
    assert tier == COMPLEX and model == "big"


def test_trace_records_span_durations() -> None:
    trace = Trace()
    with trace.span("retrieve"):
        pass
    with trace.span("generate"):
        pass
    dicts = trace.as_dicts()
    assert [d["name"] for d in dicts] == ["retrieve", "generate"]
    assert all(isinstance(d["duration_ms"], float) for d in dicts)
