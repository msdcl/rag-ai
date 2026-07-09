"""Model routing / cascade.

Not every question needs the biggest model. A simple lookup ("how many
customers") is cheap and easy; a multi-join, multi-condition analytical question
is where a stronger model earns its cost. The router classifies the question and
picks a model *tier*, so easy traffic is served cheaply and only hard traffic
escalates — validated on the eval harness so quality doesn't slip.

The heuristic here is deliberately transparent (keyword + length signals). In
production you'd calibrate the threshold against the eval set, or learn it.
"""

from __future__ import annotations

import re

# Signals that a question is analytically complex (joins, grouping, ranking,
# time-bucketing, multiple conditions) and worth escalating to the strong model.
_COMPLEX_SIGNALS = (
    "per ", "each", "by ", "average", "avg", "trend", "over time", "monthly",
    "compare", "correlation", "top ", "rank", "most", "least", "between",
    "more than", "less than", "group", "join", "and ", " or ",
)

_TOKEN_RE = re.compile(r"[a-z0-9]+")

SIMPLE = "simple"
COMPLEX = "complex"


def classify(question: str) -> str:
    """Return ``SIMPLE`` or ``COMPLEX`` for ``question``."""
    text = question.lower()
    signal_hits = sum(1 for s in _COMPLEX_SIGNALS if s in text)
    long_question = len(_TOKEN_RE.findall(text)) > 12
    return COMPLEX if (signal_hits >= 2 or long_question) else SIMPLE


class ModelRouter:
    """Chooses a model name per question, escalating only complex ones."""

    def __init__(self, *, simple_model: str, complex_model: str) -> None:
        self._simple = simple_model
        self._complex = complex_model

    def route(self, question: str) -> tuple[str, str]:
        """Return ``(tier, model_name)`` for ``question``."""
        tier = classify(question)
        return tier, (self._complex if tier == COMPLEX else self._simple)
