"""Unit tests for visualization selection."""

from __future__ import annotations

from app.models import Visualization
from app.ports.sql_engine import QueryResult
from app.rag.visualizer import choose_visualization


def _result(columns: list[str], rows: list[dict[str, object]]) -> QueryResult:
    return QueryResult(columns=columns, rows=rows)


def test_explicit_choice_is_honoured() -> None:
    result = _result(["a", "b"], [{"a": "x", "b": 1}])
    assert choose_visualization(result, requested=Visualization.BAR) is Visualization.BAR


def test_single_scalar_is_number() -> None:
    result = _result(["avg_total"], [{"avg_total": 42.5}])
    assert choose_visualization(result, requested=Visualization.AUTO) is Visualization.NUMBER


def test_temporal_label_is_line() -> None:
    rows = [
        {"order_month": "2026-01", "revenue": 10.0},
        {"order_month": "2026-02", "revenue": 20.0},
    ]
    result = _result(["order_month", "revenue"], rows)
    assert choose_visualization(result, requested=Visualization.AUTO) is Visualization.LINE


def test_few_categories_is_pie() -> None:
    rows = [{"status": "paid", "n": 5}, {"status": "shipped", "n": 3}]
    result = _result(["status", "n"], rows)
    assert choose_visualization(result, requested=Visualization.AUTO) is Visualization.PIE


def test_many_categories_is_bar() -> None:
    rows = [{"cat": f"c{i}", "n": i} for i in range(12)]
    result = _result(["cat", "n"], rows)
    assert choose_visualization(result, requested=Visualization.AUTO) is Visualization.BAR


def test_ranking_with_id_column_is_bar() -> None:
    # A "top customers" result of [id, name, total_spend]: the id column is
    # ignored, leaving a name->measure ranking that should render as a bar.
    rows = [
        {"id": 1, "name": "Alice", "total_spend": 900.0},
        {"id": 2, "name": "Bob", "total_spend": 750.0},
    ]
    result = _result(["id", "name", "total_spend"], rows)
    assert choose_visualization(result, requested=Visualization.AUTO) is Visualization.BAR


def test_wide_result_is_table() -> None:
    rows = [{"a": 1, "b": 2, "c": 3}]
    result = _result(["a", "b", "c"], rows)
    assert choose_visualization(result, requested=Visualization.AUTO) is Visualization.TABLE


def test_empty_result_is_table() -> None:
    result = _result(["a", "b"], [])
    assert choose_visualization(result, requested=Visualization.AUTO) is Visualization.TABLE
