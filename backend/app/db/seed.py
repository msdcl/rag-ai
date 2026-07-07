"""Seed the sample ecommerce SQLite database.

Idempotent: drops and recreates all tables, then populates them with
deterministic Faker data (fixed seed) so results are reproducible across machines
and CI. Run with ``python -m app.db.seed`` or ``make seed``.

The schema is deliberately broad — a realistic online-store data model with ~30
tables — so the NL->SQL pipeline can be exercised on every query shape:

  * hierarchies          — categories.parent_id (self-reference)
  * many-to-many         — product_tags, review_votes
  * long join chains     — order -> shipment -> shipment_items -> order_items
  * money & consistency  — order totals derived from their items
  * time series          — created_at / order_date across a 1-year window
  * status enums         — orders, payments, shipments, returns, tickets
  * ratings & proportions— reviews, order status mix
  * geography            — countries -> customers / brands / suppliers
  * nullable columns     — delivered_at, resolved_at, coupon_id, comment

Row counts are intentionally small; breadth (tables/relationships) matters more
than volume for testing query generation.
"""

from __future__ import annotations

import random
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from faker import Faker

from app.config import get_settings
from app.logging import configure_logging, get_logger

logger = get_logger(__name__)

SEED = 42

# --- reference / lookup data ------------------------------------------------
COUNTRIES = [
    ("US", "United States", "North America"),
    ("CA", "Canada", "North America"),
    ("MX", "Mexico", "North America"),
    ("UK", "United Kingdom", "Europe"),
    ("DE", "Germany", "Europe"),
    ("FR", "France", "Europe"),
    ("ES", "Spain", "Europe"),
    ("IN", "India", "Asia"),
    ("JP", "Japan", "Asia"),
    ("SG", "Singapore", "Asia"),
    ("AU", "Australia", "Oceania"),
    ("BR", "Brazil", "South America"),
]

# Top-level categories and their children (parent -> [children]).
CATEGORY_TREE = {
    "Electronics": ["Laptops", "Smartphones", "Audio", "Cameras"],
    "Home & Kitchen": ["Cookware", "Furniture", "Appliances"],
    "Clothing": ["Men", "Women", "Kids"],
    "Sports & Outdoors": ["Fitness", "Camping", "Cycling"],
    "Books": ["Fiction", "Non-Fiction", "Children"],
}

CUSTOMER_GROUPS = [
    ("Retail", 0.0),
    ("Wholesale", 10.0),
    ("VIP", 5.0),
    ("Employee", 25.0),
]
PAYMENT_METHODS = ["Credit Card", "PayPal", "Bank Transfer", "Gift Card", "Cash on Delivery"]
SHIPPING_METHODS = [
    ("Standard", 5.00, 5),
    ("Express", 15.00, 2),
    ("Next Day", 25.00, 1),
    ("Pickup", 0.00, 0),
]
TAGS = [
    "new", "sale", "bestseller", "eco-friendly", "limited-edition", "premium",
    "clearance", "gift-idea", "trending", "refurbished", "handmade", "imported",
]
ORDER_STATUSES = ("pending", "paid", "shipped", "delivered", "cancelled", "refunded")
ORDER_STATUS_WEIGHTS = (0.08, 0.15, 0.18, 0.42, 0.09, 0.08)
PAYMENT_STATUSES = ("authorized", "captured", "failed", "refunded")
SHIPMENT_STATUSES = ("preparing", "in_transit", "delivered", "returned")
RETURN_REASONS = ("defective", "wrong_item", "no_longer_needed", "too_small", "too_large")
TICKET_STATUSES = ("open", "pending", "resolved", "closed")
TICKET_PRIORITIES = ("low", "medium", "high", "urgent")
COLORS = ("Black", "White", "Blue", "Red", "Green", "Grey")
SIZES = ("XS", "S", "M", "L", "XL")

_SCHEMA = """
CREATE TABLE countries (
    id     INTEGER PRIMARY KEY,
    code   TEXT NOT NULL UNIQUE,
    name   TEXT NOT NULL,
    region TEXT NOT NULL
);

CREATE TABLE categories (
    id        INTEGER PRIMARY KEY,
    name      TEXT NOT NULL,
    slug      TEXT NOT NULL UNIQUE,
    parent_id INTEGER REFERENCES categories(id)
);

CREATE TABLE brands (
    id           INTEGER PRIMARY KEY,
    name         TEXT NOT NULL UNIQUE,
    country_id   INTEGER REFERENCES countries(id),
    founded_year INTEGER
);

CREATE TABLE suppliers (
    id            INTEGER PRIMARY KEY,
    name          TEXT NOT NULL,
    country_id    INTEGER REFERENCES countries(id),
    contact_email TEXT,
    rating        REAL
);

CREATE TABLE warehouses (
    id         INTEGER PRIMARY KEY,
    name       TEXT NOT NULL,
    country_id INTEGER REFERENCES countries(id),
    capacity   INTEGER NOT NULL
);

CREATE TABLE customer_groups (
    id           INTEGER PRIMARY KEY,
    name         TEXT NOT NULL UNIQUE,
    discount_pct REAL NOT NULL
);

CREATE TABLE payment_methods (
    id   INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE
);

CREATE TABLE shipping_methods (
    id         INTEGER PRIMARY KEY,
    name       TEXT NOT NULL UNIQUE,
    base_cost  REAL NOT NULL,
    est_days   INTEGER NOT NULL
);

CREATE TABLE tags (
    id   INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE
);

CREATE TABLE products (
    id          INTEGER PRIMARY KEY,
    name        TEXT NOT NULL,
    sku         TEXT NOT NULL UNIQUE,
    category_id INTEGER NOT NULL REFERENCES categories(id),
    brand_id    INTEGER REFERENCES brands(id),
    supplier_id INTEGER REFERENCES suppliers(id),
    price       REAL NOT NULL,
    cost        REAL NOT NULL,
    weight_kg   REAL,
    is_active   INTEGER NOT NULL DEFAULT 1,
    created_at  TEXT NOT NULL
);

CREATE TABLE product_variants (
    id          INTEGER PRIMARY KEY,
    product_id  INTEGER NOT NULL REFERENCES products(id),
    sku         TEXT NOT NULL UNIQUE,
    color       TEXT,
    size        TEXT,
    price_delta REAL NOT NULL DEFAULT 0,
    stock       INTEGER NOT NULL
);

CREATE TABLE product_images (
    id         INTEGER PRIMARY KEY,
    product_id INTEGER NOT NULL REFERENCES products(id),
    url        TEXT NOT NULL,
    is_primary INTEGER NOT NULL DEFAULT 0,
    position   INTEGER NOT NULL
);

CREATE TABLE product_tags (
    product_id INTEGER NOT NULL REFERENCES products(id),
    tag_id     INTEGER NOT NULL REFERENCES tags(id),
    PRIMARY KEY (product_id, tag_id)
);

CREATE TABLE inventory_levels (
    id            INTEGER PRIMARY KEY,
    variant_id    INTEGER NOT NULL REFERENCES product_variants(id),
    warehouse_id  INTEGER NOT NULL REFERENCES warehouses(id),
    quantity      INTEGER NOT NULL,
    reorder_level INTEGER NOT NULL
);

CREATE TABLE customers (
    id                INTEGER PRIMARY KEY,
    name              TEXT NOT NULL,
    email             TEXT NOT NULL UNIQUE,
    phone             TEXT,
    country_id        INTEGER REFERENCES countries(id),
    customer_group_id INTEGER REFERENCES customer_groups(id),
    created_at        TEXT NOT NULL
);

CREATE TABLE addresses (
    id          INTEGER PRIMARY KEY,
    customer_id INTEGER NOT NULL REFERENCES customers(id),
    type        TEXT NOT NULL,
    line1       TEXT NOT NULL,
    city        TEXT NOT NULL,
    postal_code TEXT,
    country_id  INTEGER REFERENCES countries(id),
    is_default  INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE coupons (
    id            INTEGER PRIMARY KEY,
    code          TEXT NOT NULL UNIQUE,
    discount_type TEXT NOT NULL,
    discount_value REAL NOT NULL,
    valid_from    TEXT NOT NULL,
    valid_to      TEXT NOT NULL,
    max_uses      INTEGER,
    times_used    INTEGER NOT NULL DEFAULT 0,
    is_active     INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE carts (
    id          INTEGER PRIMARY KEY,
    customer_id INTEGER REFERENCES customers(id),
    status      TEXT NOT NULL,
    created_at  TEXT NOT NULL
);

CREATE TABLE cart_items (
    id         INTEGER PRIMARY KEY,
    cart_id    INTEGER NOT NULL REFERENCES carts(id),
    variant_id INTEGER NOT NULL REFERENCES product_variants(id),
    quantity   INTEGER NOT NULL
);

CREATE TABLE orders (
    id                  INTEGER PRIMARY KEY,
    customer_id         INTEGER NOT NULL REFERENCES customers(id),
    order_date          TEXT NOT NULL,
    status              TEXT NOT NULL,
    shipping_address_id INTEGER REFERENCES addresses(id),
    billing_address_id  INTEGER REFERENCES addresses(id),
    shipping_method_id  INTEGER REFERENCES shipping_methods(id),
    coupon_id           INTEGER REFERENCES coupons(id),
    subtotal            REAL NOT NULL,
    discount            REAL NOT NULL DEFAULT 0,
    shipping_cost       REAL NOT NULL DEFAULT 0,
    total               REAL NOT NULL
);

CREATE TABLE order_items (
    id         INTEGER PRIMARY KEY,
    order_id   INTEGER NOT NULL REFERENCES orders(id),
    variant_id INTEGER NOT NULL REFERENCES product_variants(id),
    product_id INTEGER NOT NULL REFERENCES products(id),
    quantity   INTEGER NOT NULL,
    unit_price REAL NOT NULL,
    discount   REAL NOT NULL DEFAULT 0
);

CREATE TABLE payments (
    id                INTEGER PRIMARY KEY,
    order_id          INTEGER NOT NULL REFERENCES orders(id),
    payment_method_id INTEGER NOT NULL REFERENCES payment_methods(id),
    amount            REAL NOT NULL,
    status            TEXT NOT NULL,
    paid_at           TEXT
);

CREATE TABLE shipments (
    id           INTEGER PRIMARY KEY,
    order_id     INTEGER NOT NULL REFERENCES orders(id),
    warehouse_id INTEGER REFERENCES warehouses(id),
    carrier      TEXT NOT NULL,
    tracking_number TEXT,
    status       TEXT NOT NULL,
    shipped_at   TEXT,
    delivered_at TEXT
);

CREATE TABLE shipment_items (
    id            INTEGER PRIMARY KEY,
    shipment_id   INTEGER NOT NULL REFERENCES shipments(id),
    order_item_id INTEGER NOT NULL REFERENCES order_items(id),
    quantity      INTEGER NOT NULL
);

CREATE TABLE returns (
    id            INTEGER PRIMARY KEY,
    order_id      INTEGER NOT NULL REFERENCES orders(id),
    reason        TEXT NOT NULL,
    status        TEXT NOT NULL,
    requested_at  TEXT NOT NULL,
    refund_amount REAL NOT NULL DEFAULT 0
);

CREATE TABLE return_items (
    id            INTEGER PRIMARY KEY,
    return_id     INTEGER NOT NULL REFERENCES returns(id),
    order_item_id INTEGER NOT NULL REFERENCES order_items(id),
    quantity      INTEGER NOT NULL
);

CREATE TABLE reviews (
    id          INTEGER PRIMARY KEY,
    product_id  INTEGER NOT NULL REFERENCES products(id),
    customer_id INTEGER NOT NULL REFERENCES customers(id),
    order_id    INTEGER REFERENCES orders(id),
    rating      INTEGER NOT NULL,
    title       TEXT,
    comment     TEXT,
    is_verified INTEGER NOT NULL DEFAULT 0,
    created_at  TEXT NOT NULL
);

CREATE TABLE review_votes (
    id          INTEGER PRIMARY KEY,
    review_id   INTEGER NOT NULL REFERENCES reviews(id),
    customer_id INTEGER NOT NULL REFERENCES customers(id),
    is_helpful  INTEGER NOT NULL
);

CREATE TABLE wishlists (
    id          INTEGER PRIMARY KEY,
    customer_id INTEGER NOT NULL REFERENCES customers(id),
    name        TEXT NOT NULL,
    created_at  TEXT NOT NULL
);

CREATE TABLE wishlist_items (
    id          INTEGER PRIMARY KEY,
    wishlist_id INTEGER NOT NULL REFERENCES wishlists(id),
    product_id  INTEGER NOT NULL REFERENCES products(id),
    added_at    TEXT NOT NULL
);

CREATE TABLE support_tickets (
    id          INTEGER PRIMARY KEY,
    customer_id INTEGER NOT NULL REFERENCES customers(id),
    order_id    INTEGER REFERENCES orders(id),
    subject     TEXT NOT NULL,
    status      TEXT NOT NULL,
    priority    TEXT NOT NULL,
    created_at  TEXT NOT NULL,
    resolved_at TEXT
);

CREATE TABLE ticket_messages (
    id         INTEGER PRIMARY KEY,
    ticket_id  INTEGER NOT NULL REFERENCES support_tickets(id),
    sender     TEXT NOT NULL,
    message    TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE loyalty_transactions (
    id          INTEGER PRIMARY KEY,
    customer_id INTEGER NOT NULL REFERENCES customers(id),
    points      INTEGER NOT NULL,
    type        TEXT NOT NULL,
    created_at  TEXT NOT NULL
);

CREATE INDEX idx_categories_parent ON categories(parent_id);
CREATE INDEX idx_products_category ON products(category_id);
CREATE INDEX idx_products_brand ON products(brand_id);
CREATE INDEX idx_variants_product ON product_variants(product_id);
CREATE INDEX idx_inventory_variant ON inventory_levels(variant_id);
CREATE INDEX idx_customers_country ON customers(country_id);
CREATE INDEX idx_addresses_customer ON addresses(customer_id);
CREATE INDEX idx_orders_customer ON orders(customer_id);
CREATE INDEX idx_orders_status ON orders(status);
CREATE INDEX idx_order_items_order ON order_items(order_id);
CREATE INDEX idx_order_items_product ON order_items(product_id);
CREATE INDEX idx_payments_order ON payments(order_id);
CREATE INDEX idx_shipments_order ON shipments(order_id);
CREATE INDEX idx_reviews_product ON reviews(product_id);
CREATE INDEX idx_reviews_customer ON reviews(customer_id);
"""


def _iso(dt: datetime) -> str:
    return dt.replace(microsecond=0).isoformat()


def _build(conn: sqlite3.Connection) -> None:
    fake = Faker()
    Faker.seed(SEED)
    rng = random.Random(SEED)
    now = datetime(2026, 6, 1, tzinfo=timezone.utc)
    window_start = now - timedelta(days=365)
    counts: dict[str, int] = {}

    def rand_date(start: datetime, end: datetime) -> datetime:
        delta = int((end - start).total_seconds())
        return start + timedelta(seconds=rng.randint(0, max(delta, 1)))

    def insert(table: str, columns: str, rows: list[tuple[Any, ...]]) -> None:
        placeholders = ", ".join(["?"] * len(columns.split(",")))
        conn.executemany(
            f"INSERT INTO {table} ({columns}) VALUES ({placeholders})", rows
        )
        counts[table] = len(rows)

    # countries
    insert(
        "countries", "id, code, name, region",
        [(i + 1, code, name, region) for i, (code, name, region) in enumerate(COUNTRIES)],
    )
    country_ids = list(range(1, len(COUNTRIES) + 1))

    # categories (top-level then children so parent ids exist)
    cat_rows: list[tuple[Any, ...]] = []
    cat_id = 1
    top_level_ids: list[int] = []
    for top, _children in CATEGORY_TREE.items():
        top_id = cat_id
        cat_rows.append((cat_id, top, top.lower().replace(" & ", "-").replace(" ", "-"), None))
        top_level_ids.append(top_id)
        cat_id += 1
    child_ids: list[int] = []
    for top_id, (_top, children) in zip(top_level_ids, CATEGORY_TREE.items()):
        for child in children:
            cat_rows.append((cat_id, child, f"{child.lower().replace(' ', '-')}-{cat_id}", top_id))
            child_ids.append(cat_id)
            cat_id += 1
    insert("categories", "id, name, slug, parent_id", cat_rows)
    leaf_category_ids = child_ids  # products live under leaf categories

    # brands
    brand_rows = [
        (i + 1, fake.unique.company()[:40], rng.choice(country_ids), rng.randint(1950, 2020))
        for i in range(12)
    ]
    insert("brands", "id, name, country_id, founded_year", brand_rows)
    brand_ids = [r[0] for r in brand_rows]

    # suppliers
    supplier_rows = [
        (i + 1, fake.unique.company()[:40], rng.choice(country_ids),
         fake.company_email(), round(rng.uniform(2.5, 5.0), 1))
        for i in range(8)
    ]
    insert("suppliers", "id, name, country_id, contact_email, rating", supplier_rows)
    supplier_ids = [r[0] for r in supplier_rows]

    # warehouses
    wh_rows = [
        (i + 1, f"{fake.city()} DC", rng.choice(country_ids), rng.randint(5000, 50000))
        for i in range(4)
    ]
    insert("warehouses", "id, name, country_id, capacity", wh_rows)
    warehouse_ids = [r[0] for r in wh_rows]

    # customer_groups, payment_methods, shipping_methods, tags
    insert(
        "customer_groups", "id, name, discount_pct",
        [(i + 1, name, pct) for i, (name, pct) in enumerate(CUSTOMER_GROUPS)],
    )
    group_ids = list(range(1, len(CUSTOMER_GROUPS) + 1))
    insert(
        "payment_methods", "id, name",
        [(i + 1, name) for i, name in enumerate(PAYMENT_METHODS)],
    )
    method_ids = list(range(1, len(PAYMENT_METHODS) + 1))
    insert(
        "shipping_methods", "id, name, base_cost, est_days",
        [(i + 1, name, cost, days) for i, (name, cost, days) in enumerate(SHIPPING_METHODS)],
    )
    ship_method_ids = list(range(1, len(SHIPPING_METHODS) + 1))
    insert("tags", "id, name", [(i + 1, name) for i, name in enumerate(TAGS)])
    tag_ids = list(range(1, len(TAGS) + 1))

    # products
    N_PRODUCTS = 40
    product_rows: list[tuple[Any, ...]] = []
    for pid in range(1, N_PRODUCTS + 1):
        price = round(rng.uniform(5, 800), 2)
        cost = round(price * rng.uniform(0.4, 0.7), 2)
        product_rows.append((
            pid, fake.unique.catch_phrase()[:60], f"SKU-P{pid:04d}",
            rng.choice(leaf_category_ids), rng.choice(brand_ids), rng.choice(supplier_ids),
            price, cost, round(rng.uniform(0.1, 12.0), 2),
            1 if rng.random() > 0.1 else 0, _iso(rand_date(window_start, now)),
        ))
    insert(
        "products",
        "id, name, sku, category_id, brand_id, supplier_id, price, cost, weight_kg, "
        "is_active, created_at",
        product_rows,
    )
    product_prices = {r[0]: r[6] for r in product_rows}

    # product_variants (2-3 per product)
    variant_rows: list[tuple[Any, ...]] = []
    variant_of_product: dict[int, list[int]] = {}
    vid = 1
    for pid in product_prices:
        for _ in range(rng.randint(2, 3)):
            variant_rows.append((
                vid, pid, f"SKU-V{vid:05d}", rng.choice(COLORS), rng.choice(SIZES),
                round(rng.uniform(-10, 40), 2), rng.randint(0, 300),
            ))
            variant_of_product.setdefault(pid, []).append(vid)
            vid += 1
    insert(
        "product_variants", "id, product_id, sku, color, size, price_delta, stock",
        variant_rows,
    )
    all_variant_ids = [r[0] for r in variant_rows]
    variant_product = {r[0]: r[1] for r in variant_rows}

    # product_images
    image_rows: list[tuple[Any, ...]] = []
    iid = 1
    for pid in product_prices:
        for pos in range(rng.randint(1, 3)):
            image_rows.append((iid, pid, fake.image_url(), 1 if pos == 0 else 0, pos))
            iid += 1
    insert("product_images", "id, product_id, url, is_primary, position", image_rows)

    # product_tags (many-to-many)
    pt_rows: set[tuple[Any, ...]] = set()
    for pid in product_prices:
        for tag_id in rng.sample(tag_ids, k=rng.randint(1, 4)):
            pt_rows.add((pid, tag_id))
    insert("product_tags", "product_id, tag_id", list(pt_rows))

    # inventory_levels (each variant in 1-2 warehouses)
    inv_rows: list[tuple[Any, ...]] = []
    inv_id = 1
    for var_id in all_variant_ids:
        for wh in rng.sample(warehouse_ids, k=rng.randint(1, 2)):
            inv_rows.append((inv_id, var_id, wh, rng.randint(0, 500), rng.randint(5, 50)))
            inv_id += 1
    insert(
        "inventory_levels", "id, variant_id, warehouse_id, quantity, reorder_level", inv_rows
    )

    # customers
    N_CUSTOMERS = 60
    customer_rows = [
        (cid, fake.name(), fake.unique.email(), fake.msisdn(),
         rng.choice(country_ids), rng.choice(group_ids), _iso(rand_date(window_start, now)))
        for cid in range(1, N_CUSTOMERS + 1)
    ]
    insert(
        "customers", "id, name, email, phone, country_id, customer_group_id, created_at",
        customer_rows,
    )
    customer_ids = [r[0] for r in customer_rows]

    # addresses (1-2 per customer)
    addr_rows: list[tuple[Any, ...]] = []
    addr_id = 1
    customer_address: dict[int, list[int]] = {}
    for cid in customer_ids:
        for i in range(rng.randint(1, 2)):
            addr_rows.append((
                addr_id, cid, rng.choice(("billing", "shipping")), fake.street_address(),
                fake.city(), fake.postcode(), rng.choice(country_ids), 1 if i == 0 else 0,
            ))
            customer_address.setdefault(cid, []).append(addr_id)
            addr_id += 1
    insert(
        "addresses", "id, customer_id, type, line1, city, postal_code, country_id, is_default",
        addr_rows,
    )

    # coupons
    coupon_rows: list[tuple[Any, ...]] = []
    for i in range(1, 9):
        dtype = rng.choice(("percent", "fixed"))
        value = rng.choice((5, 10, 15, 20)) if dtype == "percent" else rng.choice((5, 10, 25))
        vf = rand_date(window_start, now)
        coupon_rows.append((
            i, f"SAVE{value}{'PCT' if dtype == 'percent' else ''}{i}", dtype, float(value),
            _iso(vf), _iso(vf + timedelta(days=90)), rng.choice((50, 100, None)),
            rng.randint(0, 40), 1 if rng.random() > 0.3 else 0,
        ))
    insert(
        "coupons",
        "id, code, discount_type, discount_value, valid_from, valid_to, max_uses, "
        "times_used, is_active",
        coupon_rows,
    )
    coupon_ids = [r[0] for r in coupon_rows]

    # carts (some abandoned) + cart_items
    cart_rows: list[tuple[Any, ...]] = []
    cart_item_rows: list[tuple[Any, ...]] = []
    ci_id = 1
    for cart_id in range(1, 31):
        cust = rng.choice(customer_ids) if rng.random() > 0.2 else None
        status = rng.choice(("active", "abandoned", "converted"))
        cart_rows.append((cart_id, cust, status, _iso(rand_date(window_start, now))))
        for var_id in rng.sample(all_variant_ids, k=rng.randint(1, 4)):
            cart_item_rows.append((ci_id, cart_id, var_id, rng.randint(1, 3)))
            ci_id += 1
    insert("carts", "id, customer_id, status, created_at", cart_rows)
    insert("cart_items", "id, cart_id, variant_id, quantity", cart_item_rows)

    # orders + order_items (totals derived from items for consistency)
    N_ORDERS = 140
    order_rows: list[tuple[Any, ...]] = []
    order_item_rows: list[tuple[Any, ...]] = []
    oi_id = 1
    order_items_by_order: dict[int, list[int]] = {}
    for oid in range(1, N_ORDERS + 1):
        cust = rng.choice(customer_ids)
        status = rng.choices(ORDER_STATUSES, weights=ORDER_STATUS_WEIGHTS, k=1)[0]
        order_date = rand_date(window_start, now)
        addrs = customer_address.get(cust, [None])
        ship_addr = rng.choice(addrs)
        bill_addr = rng.choice(addrs)
        ship_method = rng.choice(ship_method_ids)
        shipping_cost = dict(enumerate([m[1] for m in SHIPPING_METHODS], start=1))[ship_method]
        coupon = rng.choice(coupon_ids) if rng.random() < 0.25 else None

        subtotal = 0.0
        chosen_variants = rng.sample(all_variant_ids, k=rng.randint(1, 5))
        for var_id in chosen_variants:
            pid = variant_product[var_id]
            unit_price = product_prices[pid]
            qty = rng.randint(1, 4)
            line_discount = round(unit_price * qty * rng.choice((0, 0, 0.1)), 2)
            subtotal += unit_price * qty - line_discount
            order_item_rows.append((oi_id, oid, var_id, pid, qty, unit_price, line_discount))
            order_items_by_order.setdefault(oid, []).append(oi_id)
            oi_id += 1

        subtotal = round(subtotal, 2)
        discount = round(subtotal * 0.1, 2) if coupon else 0.0
        total = round(subtotal - discount + shipping_cost, 2)
        order_rows.append((
            oid, cust, _iso(order_date), status, ship_addr, bill_addr, ship_method,
            coupon, subtotal, discount, shipping_cost, total,
        ))
    insert(
        "orders",
        "id, customer_id, order_date, status, shipping_address_id, billing_address_id, "
        "shipping_method_id, coupon_id, subtotal, discount, shipping_cost, total",
        order_rows,
    )
    insert(
        "order_items",
        "id, order_id, variant_id, product_id, quantity, unit_price, discount",
        order_item_rows,
    )
    order_status = {r[0]: r[3] for r in order_rows}
    order_total = {r[0]: r[11] for r in order_rows}
    order_date_map = {r[0]: r[2] for r in order_rows}

    # payments (paid/shipped/delivered/refunded orders have a payment)
    payment_rows: list[tuple[Any, ...]] = []
    pay_id = 1
    for oid, status in order_status.items():
        if status in ("pending", "cancelled"):
            continue
        pstatus = "refunded" if status == "refunded" else "captured"
        payment_rows.append((
            pay_id, oid, rng.choice(method_ids), order_total[oid], pstatus,
            order_date_map[oid],
        ))
        pay_id += 1
    insert(
        "payments", "id, order_id, payment_method_id, amount, status, paid_at", payment_rows
    )

    # shipments + shipment_items (shipped/delivered/refunded orders)
    shipment_rows: list[tuple[Any, ...]] = []
    shipment_item_rows: list[tuple[Any, ...]] = []
    sh_id = 1
    shi_id = 1
    for oid, status in order_status.items():
        if status not in ("shipped", "delivered", "refunded"):
            continue
        base = datetime.fromisoformat(order_date_map[oid])
        shipped = base + timedelta(days=rng.randint(1, 3))
        delivered = shipped + timedelta(days=rng.randint(1, 6)) if status != "shipped" else None
        sh_status = {"shipped": "in_transit", "delivered": "delivered", "refunded": "returned"}[
            status
        ]
        shipment_rows.append((
            sh_id, oid, rng.choice(warehouse_ids), rng.choice(("UPS", "FedEx", "DHL", "USPS")),
            fake.bothify("1Z####????"), sh_status, _iso(shipped),
            _iso(delivered) if delivered else None,
        ))
        for item_id in order_items_by_order.get(oid, []):
            shipment_item_rows.append((shi_id, sh_id, item_id, 1))
            shi_id += 1
        sh_id += 1
    insert(
        "shipments",
        "id, order_id, warehouse_id, carrier, tracking_number, status, shipped_at, delivered_at",
        shipment_rows,
    )
    insert(
        "shipment_items", "id, shipment_id, order_item_id, quantity", shipment_item_rows
    )

    # returns + return_items (subset of refunded/delivered)
    return_rows: list[tuple[Any, ...]] = []
    return_item_rows: list[tuple[Any, ...]] = []
    ret_id = 1
    reti_id = 1
    for oid, status in order_status.items():
        if status == "refunded" or (status == "delivered" and rng.random() < 0.1):
            reason = rng.choice(RETURN_REASONS)
            rstatus = rng.choice(("requested", "approved", "completed", "rejected"))
            refund = round(order_total[oid] * rng.uniform(0.3, 1.0), 2)
            return_rows.append((
                ret_id, oid, reason, rstatus, order_date_map[oid], refund,
            ))
            for item_id in order_items_by_order.get(oid, [])[:2]:
                return_item_rows.append((reti_id, ret_id, item_id, 1))
                reti_id += 1
            ret_id += 1
    insert(
        "returns", "id, order_id, reason, status, requested_at, refund_amount", return_rows
    )
    insert("return_items", "id, return_id, order_item_id, quantity", return_item_rows)

    # reviews (verified if tied to a delivered order)
    review_rows: list[tuple[Any, ...]] = []
    rev_id = 1
    delivered_orders = [o for o, s in order_status.items() if s == "delivered"]
    for pid in product_prices:
        for _ in range(rng.randint(0, 6)):
            tied_order = (
                rng.choice(delivered_orders) if delivered_orders and rng.random() < 0.6 else None
            )
            comment = fake.sentence(nb_words=12) if rng.random() > 0.2 else None
            review_rows.append((
                rev_id, pid, rng.choice(customer_ids), tied_order, rng.randint(1, 5),
                fake.sentence(nb_words=4)[:60], comment,
                1 if tied_order else 0, _iso(rand_date(window_start, now)),
            ))
            rev_id += 1
    insert(
        "reviews",
        "id, product_id, customer_id, order_id, rating, title, comment, is_verified, created_at",
        review_rows,
    )
    review_ids = [r[0] for r in review_rows]

    # review_votes (many-to-many customers<->reviews)
    vote_rows: set[tuple[Any, ...]] = set()
    vote_id = 1
    ordered_votes: list[tuple[Any, ...]] = []
    for rid in review_ids:
        for cust in rng.sample(customer_ids, k=rng.randint(0, 3)):
            key = (rid, cust)
            if key in vote_rows:
                continue
            vote_rows.add(key)
            ordered_votes.append((vote_id, rid, cust, 1 if rng.random() > 0.3 else 0))
            vote_id += 1
    insert("review_votes", "id, review_id, customer_id, is_helpful", ordered_votes)

    # wishlists + wishlist_items
    wishlist_rows: list[tuple[Any, ...]] = []
    wishlist_item_rows: list[tuple[Any, ...]] = []
    wl_id = 1
    wli_id = 1
    for cust in rng.sample(customer_ids, k=30):
        wishlist_rows.append((wl_id, cust, rng.choice(("Favourites", "Gift ideas", "Later")),
                              _iso(rand_date(window_start, now))))
        for pid in rng.sample(list(product_prices), k=rng.randint(1, 5)):
            wishlist_item_rows.append((wli_id, wl_id, pid, _iso(rand_date(window_start, now))))
            wli_id += 1
        wl_id += 1
    insert("wishlists", "id, customer_id, name, created_at", wishlist_rows)
    insert("wishlist_items", "id, wishlist_id, product_id, added_at", wishlist_item_rows)

    # support_tickets + ticket_messages
    ticket_rows: list[tuple[Any, ...]] = []
    message_rows: list[tuple[Any, ...]] = []
    tk_id = 1
    msg_id = 1
    for _ in range(25):
        cust = rng.choice(customer_ids)
        order = rng.choice(list(order_status)) if rng.random() < 0.6 else None
        status = rng.choice(TICKET_STATUSES)
        created = rand_date(window_start, now)
        resolved = (
            _iso(created + timedelta(days=rng.randint(1, 10)))
            if status in ("resolved", "closed")
            else None
        )
        ticket_rows.append((
            tk_id, cust, order, fake.sentence(nb_words=5)[:80], status,
            rng.choice(TICKET_PRIORITIES), _iso(created), resolved,
        ))
        for _ in range(rng.randint(1, 4)):
            message_rows.append((
                msg_id, tk_id, rng.choice(("customer", "agent")),
                fake.sentence(nb_words=12), _iso(created + timedelta(hours=rng.randint(1, 48))),
            ))
            msg_id += 1
        tk_id += 1
    insert(
        "support_tickets",
        "id, customer_id, order_id, subject, status, priority, created_at, resolved_at",
        ticket_rows,
    )
    insert("ticket_messages", "id, ticket_id, sender, message, created_at", message_rows)

    # loyalty_transactions
    loyalty_rows: list[tuple[Any, ...]] = []
    lt_id = 1
    for cust in rng.sample(customer_ids, k=40):
        for _ in range(rng.randint(1, 3)):
            ttype = rng.choice(("earned", "redeemed", "expired"))
            pts = rng.randint(10, 500) * (1 if ttype == "earned" else -1)
            loyalty_rows.append((lt_id, cust, pts, ttype, _iso(rand_date(window_start, now))))
            lt_id += 1
    insert("loyalty_transactions", "id, customer_id, points, type, created_at", loyalty_rows)

    logger.info("seed_complete", tables=len(counts), rows=sum(counts.values()), **counts)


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
