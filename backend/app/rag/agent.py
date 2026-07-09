"""The SQL agent: a bounded reason -> act -> observe loop.

Single-shot generation fails on hard, multi-join questions. This module turns
generation into an agent: it *acts* (runs the SQL), *observes* the outcome (the
database error), and *reasons* again (feeds the error back and regenerates),
bounded by a max-repair budget so it can never loop forever. The database is the
tool and the SQL error is the feedback signal.

Two independent knobs:

* ``max_repairs`` — error-driven repair: retry with the error in context.
* ``consistency_n`` — self-consistency: draw N candidates at a non-zero
  temperature, execute each, and return the result the most candidates agree on.
  Sampling errors out are simply discarded; the majority of the *successful*
  results wins, which suppresses one-off mistakes.

Everything is injected, so the whole loop runs offline against the fakes.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import Any

from app.errors import SqlExecutionError, UnsafeQueryError
from app.logging import get_logger
from app.ports.llm import ChatResult, LLMClient
from app.ports.sql_engine import QueryResult, SqlEngine
from app.ports.vector_store import ScoredDocument
from app.rag import nl_to_sql
from app.rag.fewshot import FewShotExample
from app.rag.validator import validate_and_secure
from app.security.cost_guard import enforce_cost

logger = get_logger(__name__)

# Errors that mean "the SQL was bad" — recoverable by regenerating. Anything else
# (LLM outage, etc.) is not something a repair prompt can fix, so it propagates.
_REPAIRABLE = (UnsafeQueryError, SqlExecutionError)


@dataclass
class AgentResult:
    """Outcome of an agentic query, with the accounting needed for tracing."""

    sql: str
    result: QueryResult
    repair_attempts: int  # regenerations after the first try (0 = worked first time)
    candidates_sampled: int  # how many self-consistency samples were drawn
    prompt_tokens: int
    completion_tokens: int


def _result_signature(result: QueryResult) -> tuple[Any, ...]:
    """Order-insensitive, value-only signature for comparing result sets."""
    rows = tuple(sorted(tuple(str(v) for v in row.values()) for row in result.rows))
    return rows


class _TokenMeter:
    def __init__(self) -> None:
        self.prompt = 0
        self.completion = 0

    def add(self, result: ChatResult) -> None:
        self.prompt += result.prompt_tokens
        self.completion += result.completion_tokens


def _repair_loop(
    llm: LLMClient,
    engine: SqlEngine,
    meter: _TokenMeter,
    *,
    question: str,
    schemas: list[ScoredDocument],
    dialect: str,
    examples: list[FewShotExample] | None,
    row_limit: int,
    max_repairs: int,
    temperature: float,
    max_full_scans: int | None,
    model: str | None,
) -> tuple[str, QueryResult, int]:
    """Generate -> validate -> cost-check -> execute, repairing on error.

    Returns ``(safe_sql, result, repair_attempts)`` or raises the last error.
    """
    previous_sql: str | None = None
    previous_error: str | None = None
    last_exc: Exception | None = None

    for attempt in range(max_repairs + 1):
        generation = nl_to_sql.generate_sql(
            llm,
            question=question,
            schemas=schemas,
            dialect=dialect,
            examples=examples,
            temperature=temperature,
            previous_sql=previous_sql,
            previous_error=previous_error,
            model=model,
        )
        meter.add(generation)
        try:
            safe_sql = validate_and_secure(generation.text, dialect=dialect, row_limit=row_limit)
            if max_full_scans is not None:
                enforce_cost(engine, safe_sql, max_full_scans=max_full_scans)
            result = engine.execute_readonly(safe_sql)
            if attempt:
                logger.info("agent_repair_succeeded", attempts=attempt)
            return safe_sql, result, attempt
        except _REPAIRABLE as exc:
            last_exc = exc
            previous_sql = generation.text
            previous_error = str(exc)
            logger.info("agent_repair_attempt", attempt=attempt + 1, error=previous_error)

    assert last_exc is not None
    raise last_exc


def run_agent(
    llm: LLMClient,
    engine: SqlEngine,
    *,
    question: str,
    schemas: list[ScoredDocument],
    dialect: str,
    examples: list[FewShotExample] | None = None,
    row_limit: int,
    max_repairs: int = 2,
    consistency_n: int = 1,
    consistency_temperature: float = 0.5,
    max_full_scans: int | None = None,
    model: str | None = None,
) -> AgentResult:
    """Run the SQL agent with error repair and optional self-consistency."""
    meter = _TokenMeter()

    if consistency_n <= 1:
        sql, result, attempts = _repair_loop(
            llm, engine, meter,
            question=question, schemas=schemas, dialect=dialect, examples=examples,
            row_limit=row_limit, max_repairs=max_repairs, temperature=0.0,
            max_full_scans=max_full_scans, model=model,
        )
        return AgentResult(sql, result, attempts, 1, meter.prompt, meter.completion)

    # Self-consistency: draw N candidates, keep the successful ones, return the
    # result set the plurality agrees on (tie-broken by first seen).
    candidates: list[tuple[str, QueryResult, int]] = []
    for _ in range(consistency_n):
        try:
            candidates.append(
                _repair_loop(
                    llm, engine, meter,
                    question=question, schemas=schemas, dialect=dialect, examples=examples,
                    row_limit=row_limit, max_repairs=max_repairs,
                    temperature=consistency_temperature, max_full_scans=max_full_scans,
                    model=model,
                )
            )
        except _REPAIRABLE:
            continue  # discard a failed sample; the majority decides

    if not candidates:
        # Every sample failed — fall back to one deterministic repair loop so the
        # caller gets a real error rather than a silent empty result.
        sql, result, attempts = _repair_loop(
            llm, engine, meter,
            question=question, schemas=schemas, dialect=dialect, examples=examples,
            row_limit=row_limit, max_repairs=max_repairs, temperature=0.0,
            max_full_scans=max_full_scans, model=model,
        )
        return AgentResult(sql, result, attempts, consistency_n, meter.prompt, meter.completion)

    votes = Counter(_result_signature(res) for _, res, _ in candidates)
    winning_signature, _ = votes.most_common(1)[0]
    sql, result, attempts = next(
        c for c in candidates if _result_signature(c[1]) == winning_signature
    )
    return AgentResult(sql, result, attempts, consistency_n, meter.prompt, meter.completion)
