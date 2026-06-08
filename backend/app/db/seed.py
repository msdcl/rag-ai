"""Seed the sample ecommerce SQLite database.

Idempotent: drops and recreates all tables, then populates them with
deterministic Faker data (fixed seed) so results are reproducible across machines
and CI. Run with ``python -m app.db.seed`` or ``make seed``.

Scale is chosen to make analytics queries interesting: rankings (top customers),
time trends (monthly sales), proportions (orders by status) and scalar
aggregates (average order value).
"""

from __future__ import annotations

import random
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

from faker import Faker

from app.config import get_settings
from app.logging import configure_logging, get_logger

logger = get_logger(__name__)

SEED = 42
N_CUSTOMERS = 120
N_PRODUCTS = 60
N_ORDERS = 450
ORDER_STATUSES = ("pending", "paid", "shipped", "delivered", "cancelled")
CATEGORIES = (
    "Electronics",
    "Books",
    "Home & Kitchen",
    "Clothing",
    "Sports & Outdoors",
    "Toys & Games",
    "Beauty",
    "Grocery",
)

_SCHEMA = """
CREATE TABLE categories (
    id   INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE
);

CREATE TABLE products (
    id          INTEGER PRIMARY KEY,
    name        TEXT NOT NULL,
    category_id INTEGER NOT NULL REFERENCES categories(id),
    price       REAL NOT NULL,
    stock       INTEGER NOT NULL,
    created_at  TEXT NOT NULL
);

CREATE TABLE customers (
    id         INTEGER PRIMARY KEY,
    name       TEXT NOT NULL,
    email      TEXT NOT NULL UNIQUE,
    country    TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE orders (
    id          INTEGER PRIMARY KEY,
    customer_id INTEGER NOT NULL REFERENCES customers(id),
    order_date  TEXT NOT NULL,
    status      TEXT NOT NULL,
    total       REAL NOT NULL
);

CREATE TABLE order_items (
    id         INTEGER PRIMARY KEY,
    order_id   INTEGER NOT NULL REFERENCES orders(id),
    product_id INTEGER NOT NULL REFERENCES products(id),
    quantity   INTEGER NOT NULL,
    unit_price REAL NOT NULL
);

CREATE TABLE reviews (
    id          INTEGER PRIMARY KEY,
    product_id  INTEGER NOT NULL REFERENCES products(id),
    customer_id INTEGER NOT NULL REFERENCES customers(id),
    rating      INTEGER NOT NULL,
    comment     TEXT,
    created_at  TEXT NOT NULL
);

CREATE INDEX idx_products_category ON products(category_id);
CREATE INDEX idx_orders_customer ON orders(customer_id);
CREATE INDEX idx_order_items_order ON order_items(order_id);
CREATE INDEX idx_order_items_product ON order_items(product_id);
CREATE INDEX idx_reviews_product ON reviews(product_id);
"""

_COUNTRIES = ("US", "UK", "India", "Germany", "Canada", "Australia", "France", "Brazil")


def _iso(dt: datetime) -> str:
    return dt.replace(microsecond=0).isoformat()


def _build(conn: sqlite3.Connection) -> None:
    fake = Faker()
    Faker.seed(SEED)
    rng = random.Random(SEED)
    now = datetime(2026, 6, 1, tzinfo=timezone.utc)
    window_start = now - timedelta(days=365)

    def random_date(start: datetime, end: datetime) -> datetime:
        delta = int((end - start).total_seconds())
        return start + timedelta(seconds=rng.randint(0, max(delta, 1)))

    # categories
    conn.executemany(
        "INSERT INTO categories (id, name) VALUES (?, ?)",
        [(i + 1, name) for i, name in enumerate(CATEGORIES)],
    )

    # products
    products: list[tuple[int, int, float]] = []  # (id, category_id, price)
    product_rows = []
    for pid in range(1, N_PRODUCTS + 1):
        category_id = rng.randint(1, len(CATEGORIES))
        price = round(rng.uniform(5, 500), 2)
        stock = rng.randint(0, 500)
        created = random_date(window_start, now)
        name = fake.unique.catch_phrase()[:60]
        product_rows.append((pid, name, category_id, price, stock, _iso(created)))
        products.append((pid, category_id, price))
    conn.executemany(
        "INSERT INTO products (id, name, category_id, price, stock, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        product_rows,
    )

    # customers
    customer_rows = []
    for cid in range(1, N_CUSTOMERS + 1):
        created = random_date(window_start, now)
        customer_rows.append(
            (
                cid,
                fake.name(),
                fake.unique.email(),
                rng.choice(_COUNTRIES),
                _iso(created),
            )
        )
    conn.executemany(
        "INSERT INTO customers (id, name, email, country, created_at) VALUES (?, ?, ?, ?, ?)",
        customer_rows,
    )

    # orders + order_items (compute totals from items for referential consistency)
    order_rows = []
    item_rows = []
    item_id = 1
    # Weight statuses toward completed sales.
    status_weights = [0.08, 0.17, 0.20, 0.45, 0.10]
    for oid in range(1, N_ORDERS + 1):
        customer_id = rng.randint(1, N_CUSTOMERS)
        order_date = random_date(window_start, now)
        status = rng.choices(ORDER_STATUSES, weights=status_weights, k=1)[0]
        n_items = rng.randint(1, 5)
        total = 0.0
        chosen = rng.sample(products, k=min(n_items, len(products)))
        for pid, _cat, price in chosen:
            qty = rng.randint(1, 4)
            line = round(price * qty, 2)
            total += line
            item_rows.append((item_id, oid, pid, qty, price))
            item_id += 1
        order_rows.append((oid, customer_id, _iso(order_date), status, round(total, 2)))
    conn.executemany(
        "INSERT INTO orders (id, customer_id, order_date, status, total) VALUES (?, ?, ?, ?, ?)",
        order_rows,
    )
    conn.executemany(
        "INSERT INTO order_items (id, order_id, product_id, quantity, unit_price) "
        "VALUES (?, ?, ?, ?, ?)",
        item_rows,
    )

    # reviews
    review_rows = []
    rid = 1
    for pid, _cat, _price in products:
        for _ in range(rng.randint(0, 8)):
            review_rows.append(
                (
                    rid,
                    pid,
                    rng.randint(1, N_CUSTOMERS),
                    rng.randint(1, 5),
                    fake.sentence(nb_words=10) if rng.random() > 0.2 else None,
                    _iso(random_date(window_start, now)),
                )
            )
            rid += 1
    conn.executemany(
        "INSERT INTO reviews (id, product_id, customer_id, rating, comment, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        review_rows,
    )

    logger.info(
        "seed_complete",
        categories=len(CATEGORIES),
        products=len(product_rows),
        customers=len(customer_rows),
        orders=len(order_rows),
        order_items=len(item_rows),
        reviews=len(review_rows),
    )


def seed_database(db_path: Path) -> None:
    """Create (or recreate) the ecommerce database at ``db_path``."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if db_path.exists():
        db_path.unlink()
    conn = sqlite3.connect(db_path)
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        conn.executescript(_SCHEMA)
        _build(conn)
        conn.commit()
    finally:
        conn.close()


def main() -> None:
    settings = get_settings()
    configure_logging(level=settings.log_level, json=settings.log_json)
    seed_database(settings.sqlite_path)
    logger.info("seed_written", path=str(settings.sqlite_path))


if __name__ == "__main__":
    main()
