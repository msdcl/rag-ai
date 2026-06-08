"""Shared pytest fixtures.

Everything here is offline: a temporary seeded SQLite database plus the fake
adapters wired through the real container, so tests exercise the production code
paths without any network or API key.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.adapters.fakes import ScriptedLLMClient
from app.config import Settings
from app.container import Container
from app.db.seed import seed_database
from app.main import create_app

# Scripted SQL keyed to the questions used across tests/eval, so the fake LLM
# produces valid SQLite for the seeded schema deterministically.
SQL_RULES: list[tuple[str, str]] = [
    (
        r"top .* customers",
        "SELECT c.name, SUM(o.total) AS revenue FROM customers c "
        "JOIN orders o ON o.customer_id = c.id GROUP BY c.id ORDER BY revenue DESC LIMIT 5",
    ),
    (
        r"orders? by status|status",
        "SELECT status, COUNT(*) AS order_count FROM orders GROUP BY status",
    ),
    (
        r"average order value|avg .* order",
        "SELECT AVG(total) AS avg_order_value FROM orders",
    ),
    (
        r"products? .* category|how many products",
        "SELECT cat.name, COUNT(p.id) AS product_count FROM categories cat "
        "JOIN products p ON p.category_id = cat.id GROUP BY cat.id ORDER BY product_count DESC",
    ),
    (
        r"how many customers|number of customers|total customers",
        "SELECT COUNT(*) AS customer_count FROM customers",
    ),
]


@pytest.fixture(scope="session")
def seeded_db(tmp_path_factory: pytest.TempPathFactory) -> Path:
    db_path = tmp_path_factory.mktemp("data") / "ecommerce.db"
    seed_database(db_path)
    return db_path


@pytest.fixture()
def settings(seeded_db: Path) -> Settings:
    return Settings(
        openai_api_key=None,
        data_dir=str(seeded_db.parent),
        log_json=False,
        retrieval_top_k=5,
    )


@pytest.fixture()
def container(settings: Settings) -> Container:
    built = Container.build(settings, offline=True)
    # Use scripted SQL so generated queries are valid against the seeded schema.
    built.llm = ScriptedLLMClient(SQL_RULES)
    built.query_service._llm = built.llm  # rewire the service to the scripted client
    built.build_index()
    return built


@pytest.fixture()
def client(settings: Settings, container: Container) -> Iterator[TestClient]:
    app = create_app(settings=settings, container=container, index_on_startup=False)
    # Index was already built on the injected container; mark ready for /query.
    with TestClient(app) as test_client:
        yield test_client
