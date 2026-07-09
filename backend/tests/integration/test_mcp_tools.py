"""Integration tests for the MCP tool implementations (offline, no MCP SDK)."""

from __future__ import annotations

import pytest

from app.container import Container
from app.errors import UnsafeQueryError
from app.mcp_tools import list_schema, nl_to_sql, run_safe_query


def test_list_schema_returns_tables_and_columns(container: Container) -> None:
    out = list_schema(container, database="ecommerce")
    names = {t["name"] for t in out["tables"]}
    assert {"customers", "orders", "products"} <= names
    orders = next(t for t in out["tables"] if t["name"] == "orders")
    assert any(c["name"] == "status" for c in orders["columns"])


def test_nl_to_sql_answers_a_question(container: Container) -> None:
    out = nl_to_sql(container, database="ecommerce", question="orders by status")
    assert out["sql"].lower().startswith("select")
    assert out["row_count"] > 0


def test_run_safe_query_executes_readonly_select(container: Container) -> None:
    out = run_safe_query(
        container, database="ecommerce", sql="SELECT COUNT(*) AS n FROM customers"
    )
    assert out["columns"] == ["n"]
    assert out["rows"][0]["n"] > 0


def test_run_safe_query_blocks_destructive_sql(container: Container) -> None:
    with pytest.raises(UnsafeQueryError):
        run_safe_query(container, database="ecommerce", sql="DROP TABLE customers")
