"""MCP tool implementations (transport-agnostic).

These are the three capabilities QueryPilot exposes to any MCP client:

  * ``list_schema``     — what tables/columns exist in a database.
  * ``nl_to_sql``       — ask in English, get evaluated + safe SQL and its result.
  * ``run_safe_query``  — run a *caller-supplied* SQL string through the same
                          safety gate (validate -> cost guard -> read-only exec).

The logic lives here, free of any MCP dependency, so it is fully unit-testable
offline. ``mcp_server.py`` is a thin adapter that registers these with the MCP
SDK. The point of MCP: other tools/agents get the whole safe, evaluated pipeline
through one uniform interface, without re-implementing the guardrails.
"""

from __future__ import annotations

from typing import Any

from app.container import Container
from app.models import QueryRequest, Visualization
from app.rag.validator import validate_and_secure
from app.security.cost_guard import enforce_cost
from app.security.pii import mask_rows


def list_schema(container: Container, *, database: str) -> dict[str, Any]:
    """Return the tables and columns of ``database``."""
    spec = container.registry.get(database)
    engine = container.engine_for(spec)
    tables = []
    for table in engine.list_tables():
        schema = engine.get_schema(table)
        tables.append(
            {
                "name": schema.name,
                "columns": [
                    {"name": c.name, "type": c.type, "primary_key": c.primary_key}
                    for c in schema.columns
                ],
                "foreign_keys": [
                    {
                        "column": fk.column,
                        "references": f"{fk.references_table}.{fk.references_column}",
                    }
                    for fk in schema.foreign_keys
                ],
            }
        )
    return {"database": database, "tables": tables}


def nl_to_sql(container: Container, *, database: str, question: str) -> dict[str, Any]:
    """Answer a natural-language question: generate safe SQL and run it."""
    request = QueryRequest(database=database, question=question, result_type=Visualization.AUTO)
    response = container.query_service.run(request)
    return {
        "sql": response.sql,
        "columns": response.columns,
        "rows": response.rows,
        "row_count": response.row_count,
        "repair_attempts": response.repair_attempts,
        "cache_hit": response.cache_hit,
    }


def run_safe_query(container: Container, *, database: str, sql: str) -> dict[str, Any]:
    """Execute a caller-supplied SQL string through the full safety gate."""
    spec = container.registry.get(database)
    engine = container.engine_for(spec)
    settings = container.settings

    safe_sql = validate_and_secure(sql, dialect=engine.dialect, row_limit=settings.query_row_limit)
    if settings.cost_guard_enabled:
        enforce_cost(engine, safe_sql, max_full_scans=settings.cost_guard_max_scans)
    result = engine.execute_readonly(safe_sql)

    rows = result.rows
    if settings.pii_masking:
        rows, _ = mask_rows(result.columns, result.rows)
    return {
        "sql": safe_sql,
        "columns": result.columns,
        "rows": rows,
        "row_count": result.row_count,
    }
