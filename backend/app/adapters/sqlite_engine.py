"""SQLite implementation of the :class:`SqlEngine` port.

Safety properties:
  * Connections are opened **read-only** via SQLite URI ``mode=ro`` so even a
    query that slips past the validator cannot mutate data.
  * A wall-clock statement timeout is enforced with a progress handler.
  * Result sets are capped to a configurable row limit (defence in depth on top
    of the ``LIMIT`` injected by the validator).
"""

from __future__ import annotations

import sqlite3
import time
from pathlib import Path

from app.errors import SqlExecutionError
from app.ports.sql_engine import Column, ForeignKey, QueryResult, TableSchema

# SQLite's progress handler is invoked every N virtual-machine instructions.
# A modest value gives sub-millisecond timeout granularity without much overhead.
_PROGRESS_INSTRUCTIONS = 1000


class SqliteEngine:
    """Read-only SQLite engine bound to a single database file."""

    dialect = "sqlite"

    def __init__(
        self,
        db_path: Path,
        *,
        statement_timeout_ms: int = 5000,
        row_limit: int = 500,
    ) -> None:
        self._db_path = db_path
        self._statement_timeout_ms = statement_timeout_ms
        self._row_limit = row_limit

    def _connect(self) -> sqlite3.Connection:
        if not self._db_path.exists():
            raise SqlExecutionError(
                "Database file is not available; has it been seeded?",
                details={"path": str(self._db_path)},
            )
        # mode=ro => read-only; immutable=0 keeps change detection correct.
        uri = f"file:{self._db_path}?mode=ro"
        conn = sqlite3.connect(uri, uri=True, timeout=1.0)
        conn.row_factory = sqlite3.Row
        return conn

    def list_tables(self) -> list[str]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT name FROM sqlite_master "
                "WHERE type = 'table' AND name NOT LIKE 'sqlite_%' "
                "ORDER BY name"
            ).fetchall()
        return [row["name"] for row in rows]

    def get_schema(self, table: str) -> TableSchema:
        with self._connect() as conn:
            # PRAGMA cannot be parameterised; the table name is sourced from our
            # own introspection (sqlite_master), never from user input.
            if table not in set(self.list_tables()):
                raise SqlExecutionError("Unknown table", details={"table": table})
            col_rows = conn.execute(f"PRAGMA table_info('{table}')").fetchall()
            fk_rows = conn.execute(f"PRAGMA foreign_key_list('{table}')").fetchall()

        columns = [
            Column(
                name=row["name"],
                type=(row["type"] or "TEXT").upper(),
                nullable=not bool(row["notnull"]),
                primary_key=bool(row["pk"]),
            )
            for row in col_rows
        ]
        foreign_keys = [
            ForeignKey(
                column=row["from"],
                references_table=row["table"],
                references_column=row["to"],
            )
            for row in fk_rows
        ]
        return TableSchema(name=table, columns=columns, foreign_keys=foreign_keys)

    def execute_readonly(self, sql: str) -> QueryResult:
        deadline = time.monotonic() + (self._statement_timeout_ms / 1000.0)

        def _progress() -> int:
            # Returning non-zero aborts the running statement.
            return 1 if time.monotonic() > deadline else 0

        conn = self._connect()
        try:
            conn.set_progress_handler(_progress, _PROGRESS_INSTRUCTIONS)
            cursor = conn.execute(sql)
            description = cursor.description or []
            columns = [d[0] for d in description]
            fetched = cursor.fetchmany(self._row_limit)
            rows = [dict(row) for row in fetched]
            return QueryResult(columns=columns, rows=rows)
        except sqlite3.OperationalError as exc:
            message = str(exc)
            if "interrupted" in message.lower():
                raise SqlExecutionError(
                    "Query exceeded the statement timeout.",
                    details={"timeout_ms": self._statement_timeout_ms},
                ) from exc
            raise SqlExecutionError(f"Query failed: {message}") from exc
        except sqlite3.Error as exc:
            raise SqlExecutionError(f"Query failed: {exc}") from exc
        finally:
            conn.set_progress_handler(None, 0)
            conn.close()
