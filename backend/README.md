# Backend — NL→SQL RAG service

FastAPI service that turns natural-language questions into safe, read-only SQL
using schema-retrieval RAG. See the [root README](../README.md) for the full
architecture and the RAG explainer.

## Run
```bash
make setup   # venv + install (with dev extras)
make seed    # generate data/ecommerce.db
make run     # uvicorn on :8000  (OpenAPI docs at /docs)
```
Requires `OPENAI_API_KEY` in `.env` (copy `.env.example`).

## Develop
```bash
make check   # ruff + mypy --strict + pytest  (the CI gate)
make test    # pytest only — fully offline via fakes, no API key
make eval    # offline RAG eval harness; ARGS=--live to hit the real model
make format  # auto-fix lint + format
```

## API (`/api/v1`)
| Method & path        | Purpose                                            |
| -------------------- | -------------------------------------------------- |
| `GET  /databases`    | List selectable databases (for the dropdown).      |
| `POST /query`        | `{database, question, result_type}` → SQL + rows + visualization + usage. |
| `POST /index`        | Rebuild the schema vector index (incremental).     |
| `GET  /health`       | Liveness.                                          |
| `GET  /ready`        | Readiness (true once the index is built).          |
| `GET  /metrics`      | Process-lifetime request/token/cost counters.      |

## Layout
- `app/ports/` — Protocol interfaces (LLM, embedder, vector store, SQL engine).
- `app/adapters/` — OpenAI / Chroma / SQLite implementations + deterministic fakes.
- `app/rag/` — `indexer`, `retriever`, `nl_to_sql`, `validator` (sqlglot AST gate), `visualizer`.
- `app/db/` — `seed` (Faker ecommerce), `introspect`, `registry`.
- `app/container.py` — composition root (DI); `app/query_service.py` — pipeline orchestration.
- `evals/` — golden dataset + scoring harness.
