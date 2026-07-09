"""Dynamic few-shot example selection.

Instead of hard-coding the same examples in every prompt, we keep a bank of
``(question, SQL)`` pairs and, at query time, retrieve the *k most similar* past
questions to show the model. Relevant examples teach the model the schema's join
paths and idioms far more efficiently than static ones — and the bank can grow
from logged, verified queries over time.

The example questions are embedded once (lazily) with the same embedder used for
schema retrieval; selection is cosine similarity. Kept out of the vector store so
it never interferes with schema retrieval's counts/filters.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from app.ports.embedder import Embedder


@dataclass(frozen=True)
class FewShotExample:
    question: str
    sql: str


# Curated seed bank for the ecommerce schema. Chosen to cover distinct idioms:
# ranking, grouping, date bucketing, anti-joins, multi-hop joins, HAVING, and
# threshold filters — so a nearby example is available for most question shapes.
EXAMPLES: list[FewShotExample] = [
    FewShotExample(
        "top 5 customers by total spend",
        "SELECT c.name, SUM(o.total) AS revenue FROM customers c "
        "JOIN orders o ON o.customer_id = c.id GROUP BY c.id ORDER BY revenue DESC LIMIT 5",
    ),
    FewShotExample(
        "how many orders are in each status",
        "SELECT status, COUNT(*) AS order_count FROM orders GROUP BY status",
    ),
    FewShotExample(
        "monthly sales trend for the last year",
        "SELECT strftime('%Y-%m', order_date) AS month, SUM(total) AS revenue "
        "FROM orders GROUP BY month ORDER BY month",
    ),
    FewShotExample(
        "number of products in each category",
        "SELECT cat.name, COUNT(p.id) AS product_count FROM categories cat "
        "JOIN products p ON p.category_id = cat.id GROUP BY cat.id ORDER BY product_count DESC",
    ),
    FewShotExample(
        "which products have the highest average rating",
        "SELECT p.name, AVG(r.rating) AS avg_rating FROM products p "
        "JOIN reviews r ON r.product_id = p.id GROUP BY p.id "
        "HAVING COUNT(r.id) >= 3 ORDER BY avg_rating DESC LIMIT 10",
    ),
    FewShotExample(
        "customers who have never placed an order",
        "SELECT c.name FROM customers c LEFT JOIN orders o ON o.customer_id = c.id "
        "WHERE o.id IS NULL",
    ),
    FewShotExample(
        "total revenue by country",
        "SELECT co.name AS country, SUM(o.total) AS revenue FROM orders o "
        "JOIN customers c ON o.customer_id = c.id "
        "JOIN countries co ON c.country_id = co.id GROUP BY co.id ORDER BY revenue DESC",
    ),
    FewShotExample(
        "product variants that are below their reorder level",
        "SELECT pv.sku, il.quantity, il.reorder_level FROM product_variants pv "
        "JOIN inventory_levels il ON il.variant_id = pv.id "
        "WHERE il.quantity < il.reorder_level",
    ),
    FewShotExample(
        "average order value",
        "SELECT AVG(total) AS avg_order_value FROM orders",
    ),
    FewShotExample(
        "revenue by brand",
        "SELECT b.name AS brand, SUM(oi.quantity * oi.unit_price) AS revenue "
        "FROM order_items oi JOIN products p ON oi.product_id = p.id "
        "JOIN brands b ON p.brand_id = b.id GROUP BY b.id ORDER BY revenue DESC",
    ),
]


class FewShotSelector:
    """Selects the k most similar examples to a question by embedding cosine."""

    def __init__(
        self, embedder: Embedder, examples: list[FewShotExample] | None = None, *, k: int = 3
    ) -> None:
        self._embedder = embedder
        self._examples = examples if examples is not None else EXAMPLES
        self._k = k
        self._vectors: list[list[float]] | None = None  # embedded lazily on first use

    def _ensure_embedded(self) -> None:
        if self._vectors is None:
            self._vectors = self._embedder.embed_documents([e.question for e in self._examples])

    @staticmethod
    def _cosine(a: list[float], b: list[float]) -> float:
        dot = sum(x * y for x, y in zip(a, b))
        na = math.sqrt(sum(x * x for x in a)) or 1.0
        nb = math.sqrt(sum(y * y for y in b)) or 1.0
        return dot / (na * nb)

    def select(self, question: str) -> list[FewShotExample]:
        if self._k <= 0 or not self._examples:
            return []
        self._ensure_embedded()
        assert self._vectors is not None
        q = self._embedder.embed_query(question)
        scored = sorted(
            zip(self._examples, self._vectors),
            key=lambda pair: self._cosine(q, pair[1]),
            reverse=True,
        )
        return [example for example, _ in scored[: self._k]]


def render_examples(examples: list[FewShotExample]) -> str:
    """Render selected examples as a prompt block (empty string if none)."""
    if not examples:
        return ""
    blocks = [f"Question: {e.question}\nSQL: {e.sql}" for e in examples]
    return "Here are examples of correct queries:\n\n" + "\n\n".join(blocks)
