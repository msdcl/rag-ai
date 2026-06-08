"""Unit tests for the SQL safety gate."""

from __future__ import annotations

import pytest

from app.errors import UnsafeQueryError
from app.rag.validator import validate_and_secure


def _validate(sql: str, row_limit: int = 500) -> str:
    return validate_and_secure(sql, dialect="sqlite", row_limit=row_limit)


def test_allows_simple_select() -> None:
    out = _validate("SELECT id, name FROM customers")
    assert out.lower().startswith("select")
    assert "limit" in out.lower()


def test_strips_markdown_fences() -> None:
    out = _validate("```sql\nSELECT 1 AS v\n```")
    assert "select" in out.lower()
    assert "`" not in out


def test_injects_limit_when_missing() -> None:
    out = _validate("SELECT * FROM orders", row_limit=100)
    assert "limit 100" in out.lower()


def test_caps_excessive_limit() -> None:
    out = _validate("SELECT * FROM orders LIMIT 100000", row_limit=500)
    assert "limit 500" in out.lower()
    assert "100000" not in out


def test_preserves_small_limit() -> None:
    out = _validate("SELECT * FROM orders LIMIT 10", row_limit=500)
    assert "limit 10" in out.lower()


def test_allows_cte() -> None:
    out = _validate(
        "WITH totals AS (SELECT customer_id, SUM(total) s FROM orders GROUP BY customer_id) "
        "SELECT * FROM totals ORDER BY s DESC"
    )
    assert "limit" in out.lower()


@pytest.mark.parametrize(
    "sql",
    [
        "DELETE FROM orders",
        "UPDATE orders SET total = 0",
        "INSERT INTO orders (id) VALUES (1)",
        "DROP TABLE orders",
        "ALTER TABLE orders ADD COLUMN x INT",
        "SELECT 1; DROP TABLE orders",
        "PRAGMA table_info('orders')",
        "ATTACH DATABASE 'x.db' AS x",
        "SELECT * FROM orders; SELECT * FROM customers",
    ],
)
def test_rejects_unsafe_statements(sql: str) -> None:
    with pytest.raises(UnsafeQueryError):
        _validate(sql)


def test_rejects_empty() -> None:
    with pytest.raises(UnsafeQueryError):
        _validate("   ")


def test_rejects_unparseable() -> None:
    with pytest.raises(UnsafeQueryError):
        _validate("SELECT FROM WHERE )(")
