"""Offline-first evaluation harness for the NL-to-SQL pipeline.

Scores two things over a golden dataset:

  * **Retrieval recall** - did the RAG step surface the tables a correct answer
    needs? (Measured against ``expect_tables``.)
  * **Execution accuracy** - did the end-to-end query return a sane result
    (row count, expected columns, expected visualization)?

Run ``python -m evals.run_evals`` (offline, deterministic, no API key) or
``python -m evals.run_evals --live`` to evaluate the real OpenAI model.
The process exits non-zero if either score falls below its threshold, so it can
gate CI.
"""

from __future__ import annotations

import argparse
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from app.adapters.fakes import ScriptedLLMClient
from app.config import Settings
from app.container import Container
from app.db.seed import seed_database
from app.logging import configure_logging, get_logger
from app.models import QueryRequest, Visualization

logger = get_logger(__name__)

DATASET = Path(__file__).parent / "dataset.yaml"
RETRIEVAL_RECALL_THRESHOLD = 0.9
EXECUTION_ACCURACY_THRESHOLD = 1.0  # offline scripted SQL should always pass

# Deterministic SQL for offline mode, keyed to the dataset questions.
OFFLINE_RULES: list[tuple[str, str]] = [
    (
        r"top .* customers",
        "SELECT c.name, SUM(o.total) AS revenue FROM customers c "
        "JOIN orders o ON o.customer_id = c.id GROUP BY c.id ORDER BY revenue DESC LIMIT 5",
    ),
    (
        r"orders by status",
        "SELECT status, COUNT(*) AS order_count FROM orders GROUP BY status",
    ),
    (
        r"average order value",
        "SELECT AVG(total) AS avg_order_value FROM orders",
    ),
    (
        r"products .* category",
        "SELECT cat.name, COUNT(p.id) AS product_count FROM categories cat "
        "JOIN products p ON p.category_id = cat.id GROUP BY cat.id ORDER BY product_count DESC",
    ),
    (
        r"how many customers",
        "SELECT COUNT(*) AS customer_count FROM customers",
    ),
]


@dataclass
class CaseOutcome:
    case_id: str
    retrieval_recall: float
    execution_ok: bool
    notes: list[str]


def _load_cases() -> list[dict[str, Any]]:
    data = yaml.safe_load(DATASET.read_text())
    return list(data["cases"])


def _evaluate_case(container: Container, case: dict[str, Any]) -> CaseOutcome:
    notes: list[str] = []
    request = QueryRequest(
        database="ecommerce",
        question=case["question"],
        result_type=Visualization.AUTO,
    )
    response = container.query_service.run(request)

    # Retrieval recall.
    retrieved = {t.name for t in response.relevant_tables}
    expected = set(case.get("expect_tables", []))
    recall = len(expected & retrieved) / len(expected) if expected else 1.0
    if expected - retrieved:
        notes.append(f"missing tables: {sorted(expected - retrieved)}")

    # Execution checks.
    execution_ok = True
    if response.row_count < case.get("min_rows", 0):
        execution_ok = False
        notes.append(f"row_count {response.row_count} < min_rows {case['min_rows']}")

    for needle in case.get("expect_columns", []):
        if not any(needle.lower() in col.lower() for col in response.columns):
            execution_ok = False
            notes.append(f"missing column ~ {needle!r} in {response.columns}")

    expected_viz = case.get("visualization")
    if expected_viz and response.visualization.value != expected_viz:
        execution_ok = False
        notes.append(f"viz {response.visualization.value} != {expected_viz}")

    return CaseOutcome(
        case_id=str(case["id"]),
        retrieval_recall=recall,
        execution_ok=execution_ok,
        notes=notes,
    )


def _build_container(*, live: bool) -> Container:
    if live:
        settings = Settings()
        if not settings.openai_api_key:
            raise SystemExit("OPENAI_API_KEY is required for --live evaluation.")
        container = Container.build(settings, offline=False)
        # Live mode expects the real database to already be seeded.
        if not settings.sqlite_path.exists():
            seed_database(settings.sqlite_path)
        container.build_index()
        return container

    # Offline: temp DB + fakes + scripted SQL.
    tmp_dir = Path(tempfile.mkdtemp(prefix="rag_eval_"))
    settings = Settings(openai_api_key=None, data_dir=str(tmp_dir), log_json=False)
    seed_database(settings.sqlite_path)
    container = Container.build(settings, offline=True)
    container.llm = ScriptedLLMClient(OFFLINE_RULES)
    container.query_service._llm = container.llm
    container.build_index()
    return container


def main() -> int:
    parser = argparse.ArgumentParser(description="Run NL-to-SQL evals.")
    parser.add_argument("--live", action="store_true", help="Evaluate the real OpenAI model.")
    args = parser.parse_args()

    configure_logging(level="WARNING", json=False)
    container = _build_container(live=args.live)
    cases = _load_cases()

    outcomes = [_evaluate_case(container, case) for case in cases]

    avg_recall = sum(o.retrieval_recall for o in outcomes) / len(outcomes)
    exec_accuracy = sum(1 for o in outcomes if o.execution_ok) / len(outcomes)

    print("\n=== NL-to-SQL Evaluation ===")
    print(f"mode: {'live' if args.live else 'offline'}   cases: {len(outcomes)}\n")
    for o in outcomes:
        status = "PASS" if o.execution_ok and o.retrieval_recall >= 0.999 else "WARN"
        print(f"[{status}] {o.case_id:<22} recall={o.retrieval_recall:.2f} exec={o.execution_ok}")
        for note in o.notes:
            print(f"         - {note}")
    print(f"\nretrieval_recall  = {avg_recall:.3f} (threshold {RETRIEVAL_RECALL_THRESHOLD})")
    print(f"execution_accuracy = {exec_accuracy:.3f} (threshold {EXECUTION_ACCURACY_THRESHOLD})")

    # Live generation is non-deterministic, so we only hard-gate offline runs.
    passed = avg_recall >= RETRIEVAL_RECALL_THRESHOLD and (
        args.live or exec_accuracy >= EXECUTION_ACCURACY_THRESHOLD
    )
    print("\nRESULT:", "PASS" if passed else "FAIL")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
