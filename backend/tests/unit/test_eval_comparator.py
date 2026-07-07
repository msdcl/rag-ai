"""Unit tests for the eval harness's execution-accuracy comparator.

These pin the semantics of `_result_sets_match`: value-only, column-name- and
order-agnostic (unless flagged ordered), with float tolerance. Getting this
wrong silently corrupts every accuracy number the harness reports.
"""

from __future__ import annotations

from evals.run_evals import _result_sets_match


def _match(model_cols, model_rows, ref_cols, ref_rows, *, ordered=False):
    return _result_sets_match(
        model_columns=model_cols,
        model_rows=model_rows,
        ref_columns=ref_cols,
        ref_rows=ref_rows,
        ordered=ordered,
    )


def test_ignores_column_names_and_row_order() -> None:
    model = ([ "name", "rev" ], [{"name": "Bo", "rev": 20.0}, {"name": "Al", "rev": 10.0}])
    ref = (["n", "r"], [{"n": "Al", "r": 10.0}, {"n": "Bo", "r": 20.0}])
    assert _match(*model, *ref) is True


def test_float_tolerance() -> None:
    model = (["v"], [{"v": 19.999999}])
    ref = (["v"], [{"v": 20.0}])
    assert _match(*model, *ref) is True


def test_detects_wrong_value() -> None:
    model = (["name", "rev"], [{"name": "Al", "rev": 10.0}])
    ref = (["name", "rev"], [{"name": "Al", "rev": 99.0}])
    assert _match(*model, *ref) is False


def test_ordered_flag_catches_wrong_order() -> None:
    rows_a = (["v"], [{"v": 1}, {"v": 2}])
    rows_b = (["v"], [{"v": 2}, {"v": 1}])
    assert _match(*rows_a, *rows_b, ordered=False) is True
    assert _match(*rows_a, *rows_b, ordered=True) is False


def test_different_arity_never_matches() -> None:
    model = (["a", "b"], [{"a": 1, "b": 2}])
    ref = (["x"], [{"x": 1}])
    assert _match(*model, *ref) is False


def test_multiset_respects_duplicates() -> None:
    model = (["v"], [{"v": 1}, {"v": 1}, {"v": 2}])
    ref = (["v"], [{"v": 1}, {"v": 2}, {"v": 2}])
    assert _match(*model, *ref) is False
