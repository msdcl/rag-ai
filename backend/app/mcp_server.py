"""MCP server exposing QueryPilot as tools any MCP client can drive.

Thin transport wrapper over :mod:`app.mcp_tools`. The MCP SDK is imported lazily
so the rest of the app (and the test suite) does not depend on it; install it to
run the server::

    pip install "mcp[cli]"
    python -m app.mcp_server        # serves over stdio

Then point any MCP client (Claude Desktop, etc.) at this command. It gets the
full safe, evaluated NL->SQL pipeline through three tools without touching the
guardrails.
"""

# The FastMCP SDK is an optional, untyped dependency loaded lazily at runtime;
# type-checking this transport glue without it installed isn't meaningful.
# mypy: ignore-errors

from __future__ import annotations

from typing import Any

from app import mcp_tools
from app.container import Container
from app.logging import configure_logging


def build_server(container: Container) -> Any:
    """Create a FastMCP server with the three QueryPilot tools registered."""
    try:
        from mcp.server.fastmcp import FastMCP
    except ImportError as exc:  # pragma: no cover - only hit without the optional dep
        raise RuntimeError(
            "The MCP SDK is not installed. Run: pip install 'mcp[cli]'"
        ) from exc

    server = FastMCP("querypilot")

    @server.tool()
    def list_schema(database: str = "ecommerce") -> dict[str, Any]:
        """List the tables and columns available in a database."""
        return mcp_tools.list_schema(container, database=database)

    @server.tool()
    def nl_to_sql(question: str, database: str = "ecommerce") -> dict[str, Any]:
        """Answer a natural-language question with safe, evaluated SQL and its result."""
        return mcp_tools.nl_to_sql(container, database=database, question=question)

    @server.tool()
    def run_safe_query(sql: str, database: str = "ecommerce") -> dict[str, Any]:
        """Run a read-only SQL query through the safety gate (validate + cost guard)."""
        return mcp_tools.run_safe_query(container, database=database, sql=sql)

    return server


def main() -> None:  # pragma: no cover - requires the optional MCP dep + a client
    configure_logging(level="INFO", json=True)
    container = Container.build()
    container.build_index()
    build_server(container).run()


if __name__ == "__main__":  # pragma: no cover
    main()
