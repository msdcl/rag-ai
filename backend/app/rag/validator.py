"""SQL safety gate.

The LLM is *never* trusted. Before any generated SQL touches the database it must
pass this AST-based gate (parsed with ``sqlglot``, not regex, so comment tricks
and whitespace cannot bypass it). The gate guarantees:

  * the input parses as exactly **one** statement,
  * that statement is a ``SELECT`` (CTEs allowed),
  * no DML/DDL or dangerous nodes (INSERT/UPDATE/DELETE/DROP/ATTACH/PRAGMA/...),
  * a ``LIMIT`` is present (injected if missing) and capped.

This is the first of two defences; the read-only engine is the second.
"""

from __future__ import annotations

import sqlglot
from sqlglot import exp

from app.errors import UnsafeQueryError

# Expression types that must never appear anywhere in the tree.
_FORBIDDEN_NODES: tuple[type[exp.Expression], ...] = (
    exp.Insert,
    exp.Update,
    exp.Delete,
    exp.Drop,
    exp.Create,
    exp.Alter,
    exp.Command,  # catches PRAGMA, ATTACH, VACUUM, etc. parsed as commands
    exp.Transaction,
    exp.Set,
)


def _strip_fences(sql: str) -> str:
    """Remove markdown code fences the model sometimes wraps SQL in."""
    text = sql.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[-1] if "\n" in text else text
        text = text.rsplit("```", 1)[0]
    return text.strip().rstrip(";").strip()


def validate_and_secure(sql: str, *, dialect: str, row_limit: int) -> str:
    """Validate generated SQL and return a safe, limited equivalent.

    Raises:
        UnsafeQueryError: if the SQL is not a single read-only SELECT.
    """
    cleaned = _strip_fences(sql)
    if not cleaned:
        raise UnsafeQueryError("The model returned an empty query.")

    try:
        statements = sqlglot.parse(cleaned, read=dialect)
    except Exception as exc:
        raise UnsafeQueryError(
            "The generated query could not be parsed.",
            details={"sql": cleaned},
        ) from exc

    statements = [s for s in statements if s is not None]
    if len(statements) != 1:
        raise UnsafeQueryError(
            "Only a single statement is allowed.",
            details={"statement_count": len(statements)},
        )

    statement = statements[0]
    if not isinstance(statement, exp.Query):
        raise UnsafeQueryError(
            "Only read-only SELECT queries are allowed.",
            details={"statement_type": type(statement).__name__},
        )

    for node_type in _FORBIDDEN_NODES:
        if list(statement.find_all(node_type)):
            raise UnsafeQueryError(
                "The query contains a forbidden operation.",
                details={"operation": node_type.__name__.lower()},
            )

    secured = _enforce_limit(statement, row_limit=row_limit)
    return secured.sql(dialect=dialect)


def _enforce_limit(statement: exp.Query, *, row_limit: int) -> exp.Query:
    """Ensure the top-level SELECT has a LIMIT no greater than ``row_limit``."""
    existing = statement.args.get("limit")
    if existing is not None:
        try:
            current = int(existing.expression.this)
            if current <= row_limit:
                return statement
        except (AttributeError, ValueError, TypeError):
            pass  # malformed limit -> fall through and override
    limited: exp.Query = statement.limit(row_limit)
    return limited
