"""Schema-document rendering for RAG indexing.

Turns a :class:`TableSchema` into a compact, human-readable text block that is
embedded and stored in the vector store. The wording is deliberately
descriptive (column types, PKs, FKs) so semantic search over natural-language
questions retrieves the right tables.
"""

from __future__ import annotations

from app.ports.sql_engine import SqlEngine, TableSchema


def render_schema_document(schema: TableSchema) -> str:
    """Render a table schema as an embeddable text document."""
    lines = [f"Table: {schema.name}", "Columns:"]
    for col in schema.columns:
        flags = []
        if col.primary_key:
            flags.append("primary key")
        if not col.nullable:
            flags.append("not null")
        suffix = f" ({', '.join(flags)})" if flags else ""
        lines.append(f"  - {col.name}: {col.type}{suffix}")

    if schema.foreign_keys:
        lines.append("Foreign keys:")
        for fk in schema.foreign_keys:
            lines.append(f"  - {fk.column} -> {fk.references_table}.{fk.references_column}")
    return "\n".join(lines)


def load_all_schemas(engine: SqlEngine) -> list[TableSchema]:
    """Introspect every table in the engine and return their schemas."""
    return [engine.get_schema(table) for table in engine.list_tables()]
