"""Unit tests for the read-only SQLite engine and seeded schema."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.adapters.sqlite_engine import SqliteEngine
from app.errors import SqlExecutionError


def _engine(db: Path) -> SqliteEngine:
    return SqliteEngine(db, statement_timeout_ms=5000, row_limit=10)


def test_lists_expected_tables(seeded_db: Path) -> None:
    tables = set(_engine(seeded_db).list_tables())
    assert {"customers", "products", "orders", "order_items", "categories", "reviews"} <= tables


def test_schema_has_foreign_keys(seeded_db: Path) -> None:
    schema = _engine(seeded_db).get_schema("orders")
    fk_targets = {fk.references_table for fk in schema.foreign_keys}
    assert "customers" in fk_targets
    assert any(col.primary_key for col in schema.columns)


def test_executes_select(seeded_db: Path) -> None:
    result = _engine(seeded_db).execute_readonly("SELECT COUNT(*) AS n FROM customers")
    assert result.columns == ["n"]
    assert result.rows[0]["n"] == 120


def test_row_cap_enforced(seeded_db: Path) -> None:
    result = _engine(seeded_db).execute_readonly("SELECT id FROM products")
    assert result.row_count <= 10  # row_limit


def test_write_is_rejected_by_readonly_connection(seeded_db: Path) -> None:
    # Even if a write somehow reaches the engine, the read-only connection blocks it.
    with pytest.raises(SqlExecutionError):
        _engine(seeded_db).execute_readonly("DELETE FROM customers")


def test_missing_db_raises(tmp_path: Path) -> None:
    with pytest.raises(SqlExecutionError):
        _engine(tmp_path / "nope.db").list_tables()
