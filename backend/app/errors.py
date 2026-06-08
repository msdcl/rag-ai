"""Typed domain errors and their HTTP representation.

Domain code raises semantic exceptions; the API layer maps them to consistent,
RFC-7807-style JSON problem responses. Internal details (stack traces, raw
provider errors) are logged but never leaked to clients.
"""

from __future__ import annotations

from typing import Any


class AppError(Exception):
    """Base class for all expected, handled application errors.

    Attributes:
        message: Human-readable, client-safe summary.
        status_code: HTTP status to return.
        code: Stable machine-readable error code (``snake_case``).
        details: Optional structured context safe to expose to the client.
    """

    status_code: int = 500
    code: str = "internal_error"

    def __init__(
        self,
        message: str,
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or {}

    def to_problem(self) -> dict[str, Any]:
        """Serialise to an RFC-7807-style problem document."""
        problem: dict[str, Any] = {
            "type": f"about:blank#{self.code}",
            "title": self.code,
            "status": self.status_code,
            "detail": self.message,
        }
        if self.details:
            problem["details"] = self.details
        return problem


class ConfigurationError(AppError):
    """A required piece of configuration is missing or invalid."""

    status_code = 500
    code = "configuration_error"


class ValidationError(AppError):
    """Caller-supplied input failed validation."""

    status_code = 422
    code = "validation_error"


class DatabaseNotFoundError(AppError):
    """The requested database is not registered."""

    status_code = 404
    code = "database_not_found"


class UnsafeQueryError(AppError):
    """The generated SQL failed the safety gate (non-SELECT, multi-statement, etc.)."""

    status_code = 400
    code = "unsafe_query"


class SqlExecutionError(AppError):
    """The validated SQL failed to execute against the database."""

    status_code = 400
    code = "sql_execution_error"


class LLMError(AppError):
    """The upstream LLM/embedding provider failed or timed out."""

    status_code = 502
    code = "llm_error"


class IndexNotReadyError(AppError):
    """A query arrived before the schema index was built."""

    status_code = 503
    code = "index_not_ready"
