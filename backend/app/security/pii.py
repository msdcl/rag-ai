"""PII masking on result sets.

Even a correct, authorised query can surface personal data (emails, phone
numbers). We mask values in *output columns* whose names look sensitive, so the
raw values never reach the client or the logs. Masking is by column *name* (not
value sniffing) because it's predictable and cheap; the set is configurable.

This is defence-in-depth, not a substitute for access control — a column the
user is not allowed to see should be blocked upstream, not merely masked.
"""

from __future__ import annotations

import re
from typing import Any

# Substrings that mark a column as sensitive (matched case-insensitively).
DEFAULT_SENSITIVE = (
    "email",
    "phone",
    "password",
    "secret",
    "token",
    "ssn",
    "credit",
    "card",
    "dob",
    "birth",
)

_EMAIL_RE = re.compile(r"^([^@])[^@]*(@.*)$")


def _mask_scalar(column: str, value: Any) -> Any:
    if value is None:
        return None
    text = str(value)
    lower = column.lower()
    if "email" in lower:
        m = _EMAIL_RE.match(text)
        return f"{m.group(1)}***{m.group(2)}" if m else "***"
    if "phone" in lower or "card" in lower or "credit" in lower or "ssn" in lower:
        # Keep only the last two characters as a weak locator.
        return "***" + text[-2:] if len(text) > 2 else "***"
    return "***"


def sensitive_columns(columns: list[str], extra: tuple[str, ...] = ()) -> set[str]:
    """Return the subset of ``columns`` that look sensitive."""
    needles = tuple(n.lower() for n in DEFAULT_SENSITIVE + extra)
    return {c for c in columns if any(n in c.lower() for n in needles)}


def mask_rows(
    columns: list[str],
    rows: list[dict[str, Any]],
    *,
    extra: tuple[str, ...] = (),
) -> tuple[list[dict[str, Any]], list[str]]:
    """Mask sensitive columns in ``rows``.

    Returns ``(masked_rows, masked_column_names)`` so the caller can report which
    columns were redacted (useful for the audit log and UI).
    """
    targets = sensitive_columns(columns, extra)
    if not targets:
        return rows, []
    masked = [
        {col: (_mask_scalar(col, val) if col in targets else val) for col, val in row.items()}
        for row in rows
    ]
    return masked, sorted(targets)
