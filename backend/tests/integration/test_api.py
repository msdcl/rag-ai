"""End-to-end API tests via FastAPI TestClient with the offline fake graph."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_health_and_ready(client: TestClient) -> None:
    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    ready = client.get("/ready")
    assert ready.status_code == 200
    assert ready.json()["index_ready"] is True


def test_list_databases(client: TestClient) -> None:
    resp = client.get("/api/v1/databases")
    assert resp.status_code == 200
    body = resp.json()
    assert any(db["name"] == "ecommerce" for db in body)
    ecommerce = next(db for db in body if db["name"] == "ecommerce")
    # The full ecommerce schema has ~30 tables; assert a broad lower bound rather
    # than an exact count so adding a table doesn't break this test.
    assert ecommerce["table_count"] >= 20


def test_query_top_customers_returns_rows(client: TestClient) -> None:
    resp = client.post(
        "/api/v1/query",
        json={
            "database": "ecommerce",
            "question": "top 5 customers by total spend",
            "result_type": "auto",
        },
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["sql"].lower().startswith("select")
    assert body["row_count"] >= 1
    assert "revenue" in body["columns"]
    assert body["relevant_tables"]
    assert body["usage"]["prompt_tokens"] >= 0


def test_query_orders_by_status_picks_chart(client: TestClient) -> None:
    resp = client.post(
        "/api/v1/query",
        json={"database": "ecommerce", "question": "orders by status", "result_type": "auto"},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["visualization"] in {"pie", "bar"}
    assert {"status", "order_count"} <= set(body["columns"])


def test_query_scalar_is_number(client: TestClient) -> None:
    resp = client.post(
        "/api/v1/query",
        json={"database": "ecommerce", "question": "average order value", "result_type": "auto"},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["visualization"] == "number"


def test_query_unknown_database_404(client: TestClient) -> None:
    resp = client.post(
        "/api/v1/query",
        json={"database": "nope", "question": "anything", "result_type": "auto"},
    )
    assert resp.status_code == 404
    assert resp.json()["title"] == "database_not_found"


def test_reindex_is_idempotent(client: TestClient) -> None:
    resp = client.post("/api/v1/index")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body[0]["database"] == "ecommerce"
    # Already indexed at startup -> all skipped as unchanged.
    assert body[0]["skipped_unchanged"]
