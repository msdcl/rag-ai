"""Visualization selection.

If the user explicitly chose a chart type we honour it. Otherwise we infer a
sensible default from the *shape* of the result set (column count, dtypes,
whether a column looks temporal/categorical). This is a deterministic heuristic —
no extra LLM call — which keeps queries cheap and predictable.
"""

from __future__ import annotations

from numbers import Number
from typing import Any

from app.models import Visualization
from app.ports.sql_engine import QueryResult

_TEMPORAL_HINTS = ("date", "month", "year", "day", "time", "week", "created", "_at")
# Label columns whose values are categorical parts-of-a-whole suit a pie chart;
# rankings of named entities (e.g. customer "name") are better shown as bars.
_CATEGORICAL_HINTS = (
    "status",
    "type",
    "category",
    "country",
    "segment",
    "gender",
    "kind",
    "label",
    "state",
    "region",
)


def choose_visualization(
    result: QueryResult,
    *,
    requested: Visualization,
) -> Visualization:
    """Pick the visualization to render for ``result``."""
    if requested is not Visualization.AUTO:
        return requested
    return _infer(result)


def _infer(result: QueryResult) -> Visualization:
    columns = result.columns
    rows = result.rows

    # Single scalar (one row, one column) -> a big number.
    if len(rows) == 1 and len(columns) == 1:
        return Visualization.NUMBER

    if not rows or len(columns) < 2:
        return Visualization.TABLE

    # Identify a single label (categorical/temporal) column and a single numeric
    # measure, ignoring id-like columns (e.g. a "top customers" result of
    # [id, name, total_spend] is really a name->measure ranking). The frontend
    # mirrors this label/value selection when rendering.
    label_cols = [c for c in columns if not _is_numeric_column(rows, c) and not _is_id_column(c)]
    value_cols = [c for c in columns if _is_numeric_column(rows, c) and not _is_id_column(c)]

    if len(label_cols) == 1 and len(value_cols) == 1:
        label_col = label_cols[0]
        if _looks_temporal(label_col):
            return Visualization.LINE
        if _looks_categorical(label_col) and len(rows) <= 8:
            return Visualization.PIE
        return Visualization.BAR

    return Visualization.TABLE


def _is_id_column(column: str) -> bool:
    lowered = column.lower()
    return lowered == "id" or lowered.endswith("_id")


def _column_values(rows: list[dict[str, Any]], column: str) -> list[Any]:
    return [row.get(column) for row in rows if row.get(column) is not None]


def _is_numeric_column(rows: list[dict[str, Any]], column: str) -> bool:
    values = _column_values(rows, column)
    if not values:
        return False
    return all(isinstance(v, Number) and not isinstance(v, bool) for v in values)


def _looks_temporal(column: str) -> bool:
    lowered = column.lower()
    return any(hint in lowered for hint in _TEMPORAL_HINTS)


def _looks_categorical(column: str) -> bool:
    lowered = column.lower()
    return any(hint in lowered for hint in _CATEGORICAL_HINTS)
