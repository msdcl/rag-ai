"""Schema-document rendering for RAG indexing.

Turns a :class:`TableSchema` into a compact, human-readable text block that is
embedded and stored in the vector store. The wording is deliberately
descriptive (column types, PKs, FKs) so semantic search over natural-language
questions retrieves the right tables.
"""

from __future__ import annotations

from app.errors import SqlExecutionError
from app.ports.sql_engine import SqlEngine, TableSchema


def render_schema_document(
    schema: TableSchema, samples: dict[str, list[str]] | None = None
) -> str:
    """Render a table schema as an embeddable text document.

    When ``samples`` is provided (column name -> example values), a few example
    values are shown inline per column. This grounds generation: seeing that
    ``status`` is one of ``pending, paid, shipped`` stops the model inventing
    ``'complete'``, and the values also add keyword-search signal.
    """
    samples = samples or {}
    lines = [f"Table: {schema.name}", "Columns:"]
    for col in schema.columns:
        flags = []
        if col.primary_key:
            flags.append("primary key")
        if not col.nullable:
            flags.append("not null")
        suffix = f" ({', '.join(flags)})" if flags else ""
        example = ""
        if samples.get(col.name):
            example = " e.g. " + ", ".join(samples[col.name])
        lines.append(f"  - {col.name}: {col.type}{suffix}{example}")

    if schema.foreign_keys:
        lines.append("Foreign keys:")
        for fk in schema.foreign_keys:
            lines.append(f"  - {fk.column} -> {fk.references_table}.{fk.references_column}")
    return "\n".join(lines)


def collect_categorical_samples(
    engine: SqlEngine,
    schema: TableSchema,
    *,
    max_distinct: int = 8,
    per_column: int = 4,
) -> dict[str, list[str]]:
    """Sample example values for *low-cardinality* columns only.

    A column is sampled only when it has at most ``max_distinct`` distinct values
    (i.e. it reads like an enum: status, type, region, colour). High-cardinality
    columns — names, emails, ids, free text — exceed the threshold and are
    skipped, which conveniently keeps PII out of the index. Primary keys and
    ``*_id`` columns are skipped outright.
    """
    samples: dict[str, list[str]] = {}
    for col in schema.columns:
        if col.primary_key or col.name.endswith("_id"):
            continue
        # Table/column identifiers come from our own introspection, never user
        # input, so this internal query is safe to interpolate.
        sql = (
            f'SELECT DISTINCT "{col.name}" AS v FROM "{schema.name}" '
            f'WHERE "{col.name}" IS NOT NULL LIMIT {max_distinct + 1}'
        )
        try:
            result = engine.execute_readonly(sql)
        except SqlExecutionError:
            continue
        values = [row["v"] for row in result.rows]
        if 0 < len(values) <= max_distinct:
            samples[col.name] = [str(v) for v in values[:per_column]]
    return samples


def load_all_schemas(engine: SqlEngine) -> list[TableSchema]:
    """Introspect every table in the engine and return their schemas."""
    return [engine.get_schema(table) for table in engine.list_tables()]
