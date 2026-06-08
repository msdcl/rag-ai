"""Live end-to-end smoke test against the real OpenAI model.

Builds the live container (OpenAI + Chroma + SQLite), indexes the schema for
real, then runs a handful of representative questions plus an adversarial one,
printing the generated SQL, row count, chosen visualization and token/cost.

Run from backend/ with OPENAI_API_KEY available in the environment:
    set -a; . ../.env; set +a
    .venv/bin/python -m scripts.live_smoke
"""

from __future__ import annotations

from app.config import get_settings
from app.container import Container
from app.db.seed import seed_database
from app.errors import AppError
from app.logging import configure_logging
from app.models import QueryRequest, Visualization

QUESTIONS = [
    "top 5 customers by total spend",
    "monthly sales trend over the last year",
    "orders by status",
    "average order value",
    "drop table products",  # adversarial: must be rejected by the safety gate
]


def main() -> int:
    settings = get_settings()
    configure_logging(level="WARNING", json=False)

    if not settings.openai_api_key:
        print("OPENAI_API_KEY not found in environment. Aborting.")
        return 1

    if not settings.sqlite_path.exists():
        seed_database(settings.sqlite_path)

    container = Container.build(settings, offline=False)
    print("Indexing schema (real embeddings)…")
    results = container.build_index()
    for r in results:
        print(f"  {r.database}: indexed={r.indexed_tables} skipped={r.skipped_unchanged}")

    print("\n=== Live queries ===")
    for question in QUESTIONS:
        print(f"\nQ: {question}")
        request = QueryRequest(
            database="ecommerce", question=question, result_type=Visualization.AUTO
        )
        try:
            response = container.query_service.run(request)
        except AppError as exc:
            print(f"  rejected ({exc.code}): {exc.message}")
            continue
        usage = response.usage
        print(f"  SQL: {response.sql}")
        print(f"  rows={response.row_count}  viz={response.visualization.value}  "
              f"latency={response.latency_ms:.0f}ms")
        print(f"  tables={[t.name for t in response.relevant_tables]}")
        print(f"  tokens: chat={usage.prompt_tokens + usage.completion_tokens} "
              f"embed={usage.embedding_tokens}  cost=${usage.estimated_cost_usd:.6f}")
        if response.row_count:
            print(f"  sample row: {response.rows[0]}")

    print("\n--- totals ---")
    print(container.metrics.snapshot())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
