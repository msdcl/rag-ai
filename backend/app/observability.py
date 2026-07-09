"""Cost accounting and lightweight in-process metrics.

Token usage is converted to an estimated USD cost using a small static price
table. Prices change over time, so the table is a *best-effort* estimate meant
for relative comparison and guardrails, not billing.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field

from app.models import TokenUsage


@dataclass
class SpanRecord:
    """One timed stage of a request."""

    name: str
    duration_ms: float


class Trace:
    """Collects per-stage timings for a single request.

    A local stand-in for a tracing backend (Langfuse/OTel): the same span data,
    surfaced on the response and in logs, so "where did latency go?" is
    answerable without external infrastructure. Swap the sink for Langfuse by
    exporting these spans.
    """

    def __init__(self) -> None:
        self.spans: list[SpanRecord] = []

    @contextmanager
    def span(self, name: str) -> Iterator[None]:
        start = time.monotonic()
        try:
            yield
        finally:
            self.spans.append(SpanRecord(name, round((time.monotonic() - start) * 1000, 2)))

    def as_dicts(self) -> list[dict[str, float | str]]:
        return [{"name": s.name, "duration_ms": s.duration_ms} for s in self.spans]

# USD per 1K tokens. Source: OpenAI public pricing (approximate; update as needed).
_CHAT_PRICES_PER_1K: dict[str, tuple[float, float]] = {
    # model: (input_per_1k, output_per_1k)
    "gpt-4o-mini": (0.00015, 0.00060),
    "gpt-4o": (0.0025, 0.010),
}
_EMBED_PRICES_PER_1K: dict[str, float] = {
    "text-embedding-3-small": 0.00002,
    "text-embedding-3-large": 0.00013,
}


def estimate_cost_usd(
    *,
    llm_model: str,
    embedding_model: str,
    prompt_tokens: int,
    completion_tokens: int,
    embedding_tokens: int,
) -> float:
    """Estimate the USD cost of a request from token counts."""
    in_price, out_price = _CHAT_PRICES_PER_1K.get(llm_model, (0.0, 0.0))
    embed_price = _EMBED_PRICES_PER_1K.get(embedding_model, 0.0)
    cost = (
        (prompt_tokens / 1000.0) * in_price
        + (completion_tokens / 1000.0) * out_price
        + (embedding_tokens / 1000.0) * embed_price
    )
    return round(cost, 8)


@dataclass
class _Counters:
    requests: int = 0
    failures: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    embedding_tokens: int = 0
    cost_usd: float = 0.0
    total_latency_ms: float = 0.0


@dataclass
class Metrics:
    """Thread-safe process-lifetime counters exposed via ``/metrics``-style reads."""

    _lock: threading.Lock = field(default_factory=threading.Lock)
    _c: _Counters = field(default_factory=_Counters)

    def record_query(self, *, usage: TokenUsage, latency_ms: float, failed: bool) -> None:
        with self._lock:
            self._c.requests += 1
            if failed:
                self._c.failures += 1
            self._c.prompt_tokens += usage.prompt_tokens
            self._c.completion_tokens += usage.completion_tokens
            self._c.embedding_tokens += usage.embedding_tokens
            self._c.cost_usd += usage.estimated_cost_usd
            self._c.total_latency_ms += latency_ms

    def snapshot(self) -> dict[str, float | int]:
        with self._lock:
            c = self._c
            avg_latency = c.total_latency_ms / c.requests if c.requests else 0.0
            return {
                "requests": c.requests,
                "failures": c.failures,
                "prompt_tokens": c.prompt_tokens,
                "completion_tokens": c.completion_tokens,
                "embedding_tokens": c.embedding_tokens,
                "total_cost_usd": round(c.cost_usd, 6),
                "avg_latency_ms": round(avg_latency, 2),
            }
