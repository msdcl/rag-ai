"""Port: SQL engine (schema introspection + read-only execution)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol, runtime_checkable


@dataclass(frozen=True)
class Column:
    """A single column in a table schema."""

    name: str
    type: str
    nullable: bool
    primary_key: bool


@dataclass(frozen=True)
class ForeignKey:
    """A foreign-key relationship from one column to another table's column."""

    column: str
    references_table: str
    references_column: str


@dataclass(frozen=True)
class TableSchema:
    """Structural description of a single table, used for RAG indexing."""

    name: str
    columns: list[Column]
    foreign_keys: list[ForeignKey]


@dataclass(frozen=True)
class QueryResult:
    """Rows returned from a read-only query."""

    columns: list[str]
    rows: list[dict[str, Any]]

    @property
    def row_count(self) -> int:
        return len(self.rows)


@runtime_checkable
class SqlEngine(Protocol):
    """Introspects schema and executes read-only SQL with safety limits.

    The ``dialect`` is exposed so the SQL generator and validator can target the
    correct grammar (e.g. ``sqlite``).
    """

    dialect: str

    def list_tables(self) -> list[str]:
        """Return all user table names."""
        ...

    def get_schema(self, table: str) -> TableSchema:
        """Return the structural schema for a single table."""
        ...

    def execute_readonly(self, sql: str) -> QueryResult:
        """Execute a validated read-only query.

        Implementations must connect read-only, enforce a statement timeout and a
        row cap, and raise :class:`app.errors.SqlExecutionError` on failure.
        """
        ...
