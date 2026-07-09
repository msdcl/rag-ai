"""Unit tests for the self-correcting SQL agent."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.adapters.sqlite_engine import SqliteEngine
from app.errors import SqlExecutionError
from app.ports.llm import ChatResult
from app.ports.vector_store import ScoredDocument
from app.rag import agent


class ScriptedSequenceLLM:
    """Returns a fixed sequence of completions, one per call."""

    model = "scripted-sequence"

    def __init__(self, outputs: list[str]) -> None:
        self._outputs = outputs
        self.calls = 0

    def complete(
        self, *, system: str, user: str, temperature: float = 0.0, model: str | None = None
    ) -> ChatResult:
        text = self._outputs[min(self.calls, len(self._outputs) - 1)]
        self.calls += 1
        return ChatResult(text=text, prompt_tokens=10, completion_tokens=5)


def _schemas() -> list[ScoredDocument]:
    doc = "Table: orders\nColumns:\n  - id: INTEGER\n  - total: REAL\n  - status: TEXT"
    return [ScoredDocument(id="orders", document=doc, metadata={"table": "orders"}, score=1.0)]


@pytest.fixture()
def engine(seeded_db: Path) -> SqliteEngine:
    return SqliteEngine(seeded_db, statement_timeout_ms=5000, row_limit=500)


def test_first_try_success_has_zero_repairs(engine: SqliteEngine) -> None:
    llm = ScriptedSequenceLLM(["SELECT COUNT(*) AS n FROM orders"])
    out = agent.run_agent(
        llm, engine, question="how many orders", schemas=_schemas(),
        dialect="sqlite", row_limit=100, max_repairs=2,
    )
    assert out.repair_attempts == 0
    assert llm.calls == 1
    assert out.result.rows[0]["n"] > 0


def test_repairs_after_bad_sql(engine: SqliteEngine) -> None:
    # First output references a non-existent column -> execution error -> repair.
    llm = ScriptedSequenceLLM(
        [
            "SELECT nonexistent_column FROM orders",
            "SELECT COUNT(*) AS n FROM orders",
        ]
    )
    out = agent.run_agent(
        llm, engine, question="how many orders", schemas=_schemas(),
        dialect="sqlite", row_limit=100, max_repairs=2,
    )
    assert out.repair_attempts == 1
    assert llm.calls == 2
    assert out.result.rows[0]["n"] > 0


def test_gives_up_after_max_repairs(engine: SqliteEngine) -> None:
    llm = ScriptedSequenceLLM(["SELECT bad_col FROM orders"])  # always bad
    with pytest.raises(SqlExecutionError):
        agent.run_agent(
            llm, engine, question="x", schemas=_schemas(),
            dialect="sqlite", row_limit=100, max_repairs=2,
        )
    assert llm.calls == 3  # initial + 2 repairs


def test_self_consistency_picks_majority_result(engine: SqliteEngine) -> None:
    # Two candidates agree (count of orders), one disagrees (count of customers).
    # With consistency_n=3, the majority answer must win.
    llm = ScriptedSequenceLLM(
        [
            "SELECT COUNT(*) AS n FROM orders",
            "SELECT COUNT(*) AS n FROM orders",
            "SELECT COUNT(*) AS n FROM customers",
        ]
    )
    out = agent.run_agent(
        llm, engine, question="how many orders", schemas=_schemas(),
        dialect="sqlite", row_limit=100, max_repairs=0, consistency_n=3,
    )
    orders_count = engine.execute_readonly("SELECT COUNT(*) AS n FROM orders").rows[0]["n"]
    assert out.result.rows[0]["n"] == orders_count
    assert out.candidates_sampled == 3
