"""Audit logging: an immutable record of who asked what and what SQL ran.

Every query — allowed or blocked — emits one structured ``audit`` event with the
question, the generated SQL, the database/tenant, the outcome, and any redactions
or block reason. In production this stream feeds a tamper-evident store; here it
goes through the structured logger so it lands in the same JSON log pipeline and
can be shipped anywhere. The point for the security story: nothing touches the
data without leaving a trail.
"""

from __future__ import annotations

from app.logging import get_logger

logger = get_logger("audit")


def record(
    *,
    database: str,
    question: str,
    sql: str | None,
    status: str,  # "ok" | "blocked" | "error"
    row_count: int = 0,
    repair_attempts: int = 0,
    masked_columns: list[str] | None = None,
    reason: str | None = None,
) -> None:
    """Emit a single audit event."""
    logger.info(
        "audit",
        database=database,
        question=question,
        sql=sql,
        status=status,
        row_count=row_count,
        repair_attempts=repair_attempts,
        masked_columns=masked_columns or [],
        reason=reason,
    )
