# rag-ai — Natural Language → SQL with Retrieval-Augmented Generation

Ask an ecommerce database questions in plain English and get back answers as
tables or charts. A **React** frontend lets you pick a database, type a question,
and choose how to visualize the result; a **Python (FastAPI)** backend uses
**LangChain + OpenAI + a vector store** to retrieve the relevant schema, generate
safe SQL, run it, and pick a visualization.

This project is built to be **production-grade** and to **teach the core RAG
concepts** by making every step observable (you see the retrieved tables, the
generated SQL, and the token/cost/latency for each question).

```
┌────────────┐   question    ┌─────────────────────────────────────────────┐
│  React UI  │ ────────────► │ FastAPI backend                             │
│ (Vite/TS)  │               │                                             │
│  • DB pick │ ◄──────────── │ 1. Embed question  ─┐                       │
│  • result  │   rows + SQL  │ 2. Vector search    │ schema-retrieval RAG  │
│    type    │   + usage     │    (ChromaDB)      ─┘                       │
└────────────┘               │ 3. LLM writes SQL (grounded in schema)      │
                             │ 4. AST safety gate (sqlglot) + read-only    │
                             │ 5. Execute on SQLite, pick visualization    │
                             └─────────────────────────────────────────────┘
```

## What is the RAG here?

A language model can't reliably write SQL for a database it can't see, and you
can't paste a 50-table schema into every prompt. **Retrieval-Augmented
Generation** solves this:

1. **Index (once):** every table's schema is rendered to a short text document
   and converted to an embedding (a vector) with OpenAI's
   `text-embedding-3-small`. Vectors are stored in **ChromaDB**.
2. **Retrieve (per question):** the user's question is embedded and we do a
   cosine-similarity search to find the handful of tables most relevant to it.
3. **Generate (grounded):** only those retrieved schemas are injected into the
   LLM prompt, so the model writes SQL using real tables/columns — not
   hallucinated ones — while the prompt stays small and cheap.

The UI deliberately shows the **retrieved tables** and the **generated SQL** so
you can watch retrieval and generation working.

## Architecture (why it's structured this way)

The backend uses **hexagonal architecture (ports & adapters)**. Domain logic
depends on small `Protocol` interfaces (`app/ports/`), and concrete vendors live
behind them (`app/adapters/`):

| Port          | Live adapter            | Test/offline fake        |
| ------------- | ----------------------- | ------------------------ |
| `LLMClient`   | `OpenAIChatClient`      | `ScriptedLLMClient`      |
| `Embedder`    | `OpenAIEmbedder`        | `FakeEmbedder`           |
| `VectorStore` | `ChromaVectorStore`     | `InMemoryVectorStore`    |
| `SqlEngine`   | `SqliteEngine` (read-only) | —                     |

Everything is wired in one composition root (`app/container.py`) with explicit
dependency injection. That's what lets the **entire pipeline run offline with
deterministic fakes** — so tests, the eval harness, and CI need no API key.

### Production concerns baked in
- **SQL safety (defence in depth):** generated SQL must pass an `sqlglot`
  **AST** gate (single `SELECT` only; no DML/DDL/PRAGMA/multi-statement; `LIMIT`
  injected & capped) *and* runs on a **read-only** SQLite connection with a
  statement timeout and row cap.
- **Resilience:** timeouts + exponential-backoff retries on every OpenAI call;
  an on-disk embedding cache; incremental (skip-unchanged) schema indexing.
- **Observability:** structured JSON logs with a per-request correlation id;
  per-request **token + cost + latency** accounting; `/health`, `/ready`,
  `/metrics`.
- **Quality gates:** `ruff`, `mypy --strict`, `pytest`, and an **eval harness**
  scoring retrieval recall + execution accuracy — all run in CI.

## Quickstart

### Prerequisites
- Python 3.9+ and Node 18+
- An OpenAI API key (only needed to run the *live* service; tests/evals don't need one)

### Backend
```bash
cd backend
make setup                 # venv + install
make seed                  # generate the sample ecommerce SQLite DB
cp .env.example .env       # then add your OPENAI_API_KEY
make run                   # http://localhost:8000  (docs at /docs)
```

### Frontend
```bash
cd frontend
npm install
npm run dev                # http://localhost:5173 (proxies /api to :8000)
```

Open the UI, pick **ecommerce**, and try:
- "top 5 customers by total spend"
- "monthly sales trend"
- "orders by status"
- "average order value"
- "how many products are in each category"

### Everything in Docker
```bash
OPENAI_API_KEY=sk-... docker compose up --build
# UI on http://localhost:8080, API on http://localhost:8000
```

## Developing

From `backend/`:
```bash
make check    # ruff + mypy + pytest (the CI gate)
make test     # tests only (offline, fakes)
make eval     # offline RAG eval harness
make eval ARGS=--live   # evaluate the real model (needs OPENAI_API_KEY)
```

## Project layout
```
backend/
  app/
    ports/        # Protocol interfaces (the seams)
    adapters/     # OpenAI / Chroma / SQLite + deterministic fakes
    db/           # seed (Faker ecommerce), schema introspection, registry
    rag/          # indexer, retriever, nl_to_sql, validator, visualizer
    api/          # FastAPI routes (/api/v1)
    query_service.py, container.py, config.py, ...
  evals/          # golden dataset + scoring harness
  tests/          # unit + integration (offline)
frontend/
  src/
    api/          # typed client + DTOs mirroring the backend
    components/   # DatabaseSelector, QueryInput, ResultTypeSelector, ResultView, SqlDisplay
    hooks/        # useQuery (request lifecycle)
```

## Sample data
The `ecommerce` database (generated by `make seed`, deterministic via a fixed
seed) contains `categories`, `products`, `customers`, `orders`, `order_items`,
and `reviews` — enough to exercise rankings, time-trends, proportions, and
scalar aggregates.

## Extending it
- **Add a database** to the dropdown: register it in `app/db/registry.py`. If
  it's another SQLite file, nothing else changes. For Postgres/MySQL, add a new
  `SqlEngine` adapter — the rest of the pipeline is engine-agnostic.
- **Swap the model/vector store:** change the adapter wired in `app/container.py`.

## License
MIT — built as a learning + portfolio project.
