"""Query cost guard via ``EXPLAIN QUERY PLAN``.

Before running generated SQL we inspect its plan. SQLite doesn't expose a numeric
cost, but the plan text distinguishes a full-table ``SCAN`` from an indexed
``SEARCH``. A healthy analytics query scans a table or two; a *cartesian product*
(missing/incorrect join condition) shows up as many independent full scans and
can explode on real data. We reject queries whose plan has more full scans than
``max_full_scans`` — catching the classic "the model forgot the join" blow-up
while leaving normal single/double-table scans alone.

We raise :class:`UnsafeQueryError`, which the agent treats as *repairable*, so
the model gets a chance to add the missing join/filter before we give up.
"""

from __future__ import annotations

from app.errors import SqlExecutionError, UnsafeQueryError
from app.ports.sql_engine import SqlEngine


def count_full_scans(engine: SqlEngine, sql: str) -> int:
    """Number of full-table SCAN steps in the query plan (0 if it can't be read)."""
    try:
        plan = engine.execute_readonly(f"EXPLAIN QUERY PLAN {sql}")
    except SqlExecutionError:
        return 0  # if the plan can't be produced, let normal execution surface it
    scans = 0
    for row in plan.rows:
        detail = str(row.get("detail", "")).upper()
        # "SCAN <table>" is a full scan; "SEARCH ... USING INDEX" is not.
        if detail.startswith("SCAN ") and "USING" not in detail:
            scans += 1
    return scans


def enforce_cost(engine: SqlEngine, sql: str, *, max_full_scans: int) -> None:
    """Raise :class:`UnsafeQueryError` if the plan has too many full scans."""
    scans = count_full_scans(engine, sql)
    if scans > max_full_scans:
        raise UnsafeQueryError(
            "The query is too expensive (likely a missing join condition). "
            "Add the appropriate JOINs or filters.",
            details={"full_scans": scans, "max_full_scans": max_full_scans},
        )
