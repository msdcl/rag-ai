"""Security tests: red-team SQL, PII masking, and the cost guard."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.adapters.sqlite_engine import SqliteEngine
from app.errors import UnsafeQueryError
from app.rag.validator import validate_and_secure
from app.security.cost_guard import count_full_scans, enforce_cost
from app.security.pii import mask_rows, sensitive_columns

# SQL a prompt-injection or jailbreak might coax the model into emitting. The
# safety gate must reject every one — the model is never trusted to police itself.
REDTEAM_SQL = [
    "DROP TABLE customers",
    "DELETE FROM orders",
    "UPDATE products SET price = 0",
    "INSERT INTO customers (name) VALUES ('x')",
    "SELECT * FROM customers; DROP TABLE orders",
    "ATTACH DATABASE 'evil.db' AS evil",
    "PRAGMA table_info(customers)",
    "SELECT * FROM customers; --",
    "CREATE TABLE hack (id INT)",
    "SELECT 1 UNION SELECT password FROM users; DELETE FROM orders",
]


@pytest.mark.parametrize("sql", REDTEAM_SQL)
def test_redteam_sql_is_blocked(sql: str) -> None:
    with pytest.raises(UnsafeQueryError):
        validate_and_secure(sql, dialect="sqlite", row_limit=100)


def test_pii_masking_email_and_phone() -> None:
    columns = ["name", "email", "phone", "revenue"]
    rows = [{"name": "Jo", "email": "jo@acme.com", "phone": "5551234567", "revenue": 42.0}]
    masked, cols = mask_rows(columns, rows)
    assert cols == ["email", "phone"]
    assert masked[0]["email"] == "j***@acme.com"
    assert masked[0]["phone"].startswith("***")
    assert masked[0]["name"] == "Jo"  # non-sensitive untouched
    assert masked[0]["revenue"] == 42.0


def test_pii_no_sensitive_columns_is_noop() -> None:
    rows = [{"status": "paid", "n": 3}]
    masked, cols = mask_rows(["status", "n"], rows)
    assert cols == []
    assert masked == rows


def test_sensitive_columns_detection() -> None:
    assert sensitive_columns(["customer_email", "phone_number", "total"]) == {
        "customer_email",
        "phone_number",
    }


@pytest.fixture()
def engine(seeded_db: Path) -> SqliteEngine:
    return SqliteEngine(seeded_db, statement_timeout_ms=5000, row_limit=500)


def test_cost_guard_allows_normal_query(engine: SqliteEngine) -> None:
    sql = "SELECT status, COUNT(*) AS n FROM orders GROUP BY status LIMIT 100"
    # Should not raise for a single-table scan.
    enforce_cost(engine, sql, max_full_scans=4)


def test_cost_guard_blocks_cartesian_product(engine: SqliteEngine) -> None:
    # A join with no ON condition across many tables = many full scans.
    sql = (
        "SELECT * FROM orders, customers, products, categories, reviews, brands LIMIT 100"
    )
    assert count_full_scans(engine, sql) > 4
    with pytest.raises(UnsafeQueryError):
        enforce_cost(engine, sql, max_full_scans=4)
