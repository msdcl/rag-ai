# QueryPilot — Build Backlog & Learning Map

> Tasks derived from `QueryPilot-product-roadmap.md`. Each release has **Tasks** (what to build) and **Concepts** (what to learn while building it). Work top-to-bottom; check items off as you go.
>
> Suggested early order: **v0.1 → v0.2 → v0.5**, then fill in v0.3, v0.4, v0.6, v0.7, v1.0.

---

## Legend
- `[ ]` not started · `[~]` in progress · `[x]` done
- **Concept** lines = learn alongside; ✅ means you can answer the interview question for it.

---

## 📍 You are here (audit as of 2026-07-03)

Read of the actual backend. **Built stack ≠ roadmap target stack** — this shapes what's "done":

| Layer | You built | Roadmap targets |
|---|---|---|
| LLM | OpenAI (gpt-4o-mini) | Gemini / Groq |
| Vectors | ChromaDB | Supabase **pgvector** |
| Database | SQLite (read-only file) | Postgres + **RLS** |
| Hosting | localhost / docker-compose | HF Spaces / Streamlit Cloud (public URL) |
| Tracing | in-process `/metrics` + JSON logs | Langfuse Cloud |

**Snapshot by release** (updated 2026-07-09 — coding push complete, 91 tests green, evals PASS):
- **v0.1** — ✅ done (UI→API→LLM→SQL→table, retrieval-grounded, structured output). ❌ public URL deploy (external, see below). On OpenAI, not Gemini.
- **v0.2** — ✅ real execution accuracy: reference SQL + result-set comparator (value-only multiset, float-tolerant, order-aware), unit-tested, CI-gated. Only LLM-as-judge (optional) left.
- **v0.3** — ✅ **complete**: hybrid search (vector+BM25, RRF) + reranker (retrieve-wide-rerank-narrow) + sample column values + dynamic few-shot + plural stemming. (M-Schema compact repr optional/deferred.)
- **v0.4** — ✅ **complete**: self-correcting agent (generate→validate→cost-check→execute, error-repair loop, bounded retries) + self-consistency (majority vote). `repair_attempts` on the response.
- **v0.5** — ✅ SQL-safety + PII masking + EXPLAIN cost guard + audit log + prompt-injection hardening + 10-case red-team suite in CI. ⚠️ true tenant RLS stays stack-blocked (SQLite).
- **v0.6** — ✅ per-stage tracing (`trace[]`), semantic cache (embedding-similarity, LRU), model routing/cascade (simple↔complex). Langfuse export is a pluggable sink (external).
- **v1.0** — ✅ MCP server (`list_schema`, `nl_to_sql`, `run_safe_query`); logic unit-tested, SDK optional.
- **v0.7** — ❌ fine-tuning: needs training data + GPU + serving (external, see below).
- **Full DB** — ✅ ~30-table ecommerce schema (2.6k rows, zero FK violations).

**Externally-blocked (code-ready, need infra/accounts — not doable in this repo alone):**
- **Public deploy (v0.1):** app is deploy-ready (Docker); needs an HF Spaces / Streamlit Cloud account to get a live URL.
- **Langfuse tracing (v0.6):** spans are collected and shaped; needs a Langfuse Cloud key to export (swap the trace sink).
- **Fine-tuning (v0.7):** needs logged (question, SQL) pairs at volume + a GPU for LoRA + a serving endpoint; A/B on the existing harness when ready.
- **Tenant RLS (v0.5):** requires migrating to Postgres; app-layer controls are in place meanwhile.

**Known bug:** ~~[nl_to_sql.py:36](backend/app/rag/nl_to_sql.py#L36) — stray `what ` leaks into every prompt.~~ ✅ fixed 2026-07-03.

**Stack decision (2026-07-03):** ✅ **Stay on SQLite / Chroma / OpenAI** for learning velocity. Implications for the roadmap:
- Most concepts are *unaffected* — hybrid search, reranking, agent loop, evals, semantic cache, routing, fine-tuning, MCP all build fine on this stack.
- **Hybrid search (v0.3):** do it in-process — Chroma vector results + a keyword/BM25 pass over schema text, fused with reciprocal rank fusion. Same concept, no pgvector needed.
- **Tenant isolation (v0.5):** true DB-enforced RLS needs Postgres — the *one* genuinely blocked item. Adapt with app-level tenant scoping and/or per-tenant SQLite files, and learn RLS conceptually (still answer the interview Q). Revisit if you ever migrate.
- **Public deploy:** NOT blocked — SQLite + Chroma deploy fine to HF Spaces (bake the DB into the image). Keep the "live URL" goal.

**Recommended next moves:** (1) fix the prompt bug, (2) finish v0.2 properly (reference-SQL + result-set execution accuracy) — everything downstream is measured on it, (3) then pick up v0.3 hybrid search or v0.4 agent loop.

---

## v0.1 — "Hello, Query" (MVP, live on day one)
**Goal:** a stranger opens a URL and gets one real question answered.

### Tasks
- [x] React chat UI → FastAPI endpoint
- [x] FastAPI → LLM call that returns SQL as **structured output** *(OpenAI, not Gemini)*
- [x] Ground generation in schema *(retrieved, not dumped — already ahead of the roadmap here)*
- [x] Execute returned SQL, render result table
- [x] Set low temperature for determinism
- [ ] Deploy to a public URL (HF Spaces / Streamlit Cloud) — **day one** ← biggest v0.1 gap
- [~] Smoke test single-table question *(`scripts/live_smoke.py` exists; not against a public URL)*

### Concepts to learn
- [ ] LLM APIs & how a request is shaped (system/user, params)
- [ ] Prompt engineering basics
- [ ] Structured outputs (schema-constrained, not regex parsing)
- [ ] Tokens & context windows
- [ ] Decoding params (temperature/top-p) → why low temp here
- [ ] **Interview:** Why prompt before fine-tuning? · How to get reliable structured output? · What limits how much schema you can include (lost-in-the-middle)?

---

## v0.2 — "Eval Harness" (quality you can prove)
**Goal:** stop guessing whether a change helped. Build **before** adding features.

### Tasks
- [x] Golden set with **reference SQL** per case *(`evals/dataset.yaml` — each case now has a trusted `reference_sql` + optional `ordered` flag)*
- [x] **Validity** metric (does the SQL run?)
- [x] **Execution accuracy** = result set matches the **reference SQL's** result *(value-only multiset comparator in `run_evals.py`; column-name- & order-agnostic, float-tolerant; `ordered` for rankings — done 2026-07-03)*
- [x] Comparator pinned by unit tests *(`tests/unit/test_eval_comparator.py`, 6 cases)*
- [x] Wire the harness into GitHub Actions CI
- [x] Make CI **fail the build** on regression *(non-zero exit under thresholds)*
- [ ] (Optional) LLM-as-judge for open-ended cases, with a rubric

### Concepts to learn
- [ ] Evaluation of LLM features (offline golden set + CI)
- [ ] Execution accuracy vs exact-match
- [ ] LLM-as-judge + its risks (bias, inconsistency, cost) and calibration
- [ ] Regression testing for prompts
- [ ] Benchmarks: Spider, BIRD
- [ ] **Interview:** How do you evaluate an LLM feature? · Why is string match wrong for SQL? · What is LLM-as-judge and its risks?

---

## v0.3 — "Smart Context" (RAG + schema linking)
**Goal:** work on a real, wide schema without blowing the context window.

### Tasks
- [x] Retrieve relevant tables instead of schema-dumping *(embed→vector search, scoped per DB; on Chroma not pgvector)*
- [x] Incremental content-hash indexing *(bonus, not in roadmap — `indexer.py`)*
- [x] **Hybrid search** (keyword + vector) *(dense vector + in-process BM25, fused with Reciprocal Rank Fusion — `app/rag/hybrid.py` + `retriever.py`; unit-tested; `hybrid_search`/`rrf_k` config flags — done 2026-07-03)*
- [x] Add a **reranker** over retrieved candidates *(`reranker.py` — blends name-overlap with first-stage rank; behind a `Reranker` protocol for a cross-encoder swap)*
- [x] Include a few sample column values in context *(`introspect.collect_categorical_samples` — enums only, keeps PII out)*
- [ ] Compact schema representation (research **M-Schema**) *(optional — deferred)*
- [x] **Dynamic few-shot:** retrieve k most-similar past questions *(`fewshot.py` — embedding similarity over a curated bank)*
- [x] Prove on harness *(evals PASS on the 33-table schema; retrieve-wide→rerank-narrow)*

### Concepts to learn
- [ ] Embeddings
- [ ] Chunking strategies
- [ ] Vector vs hybrid search (reciprocal rank fusion)
- [ ] Reranking
- [ ] Context engineering (vs prompt engineering)
- [ ] Schema linking
- [ ] **Interview:** Walk me through your RAG pipeline · Vector vs hybrid search? · What is context engineering?

---

## v0.4 — "The Agent" (self-correcting)
**Goal:** answer multi-step questions single-shot generation gets wrong.

### Tasks
- [x] Build a reason→act→observe loop *(`agent.py`: generate→validate→cost-check→execute)*
- [x] On DB error, feed error back into context and regenerate *(`previous_sql`/`previous_error` repair prompt)*
- [x] Cap iterations / cost *(`agent_max_repairs`)*
- [ ] Decompose complex questions into sub-queries (**DIN-SQL**/**MAC-SQL**) *(optional — deferred)*
- [x] **Self-consistency:** sample N candidates, pick by execution agreement *(`self_consistency_n`, majority vote)*
- [x] Repair path unit-tested (bad SQL → recover; give up after max) & `repair_attempts` surfaced

### Concepts to learn
- [ ] Agents (reason→act→observe)
- [ ] Tool / function calling
- [ ] Planning & decomposition
- [ ] Reflection / error-driven repair
- [ ] Self-consistency
- [ ] **Interview:** What makes it an "agent" vs a prompt? · How do you handle tool failures? · Multi-agent vs single agent?

---

## v0.5 — "Trust & Safety" (fintech-grade — your signature)
**Goal:** safe to point at real, multi-tenant data. The showstopper.

### Tasks
- [x] **Read-only** enforcement + statement allowlist *(sqlglot AST gate + `mode=ro` engine — defence in depth, `validator.py` + `sqlite_engine.py`)*
- [ ] **Tenant isolation** — ⚠️ true Postgres RLS blocked on SQLite (needs migration). App-layer scoping in place; learn RLS conceptually for the interview Q.
- [x] Cost guards: `LIMIT` + row cap + timeout **+ EXPLAIN full-scan guard** *(`cost_guard.py` — rejects cartesian blow-ups, repairable)*
- [x] **PII masking** on sensitive columns *(`pii.py` — email/phone/card redaction by column name)*
- [x] **Prompt-injection defence:** system prompt declares schema+question untrusted; validator blocks any non-SELECT regardless
- [x] **Audit log:** dedicated question→SQL→outcome event on ok/blocked/error *(`audit.py`)*
- [x] Red-team test set blocked + tested in CI *(`test_security.py` — 10 destructive/injection strings)*

### Concepts to learn
- [ ] AI security fundamentals
- [ ] Prompt injection & defences
- [ ] OWASP LLM Top 10
- [ ] Guardrails
- [ ] Least-privilege & multi-tenant isolation (RLS)
- [ ] **Interview:** What's prompt injection & how to defend? · How do you guarantee tenant isolation? · Name OWASP LLM Top 10 risks → mapped to your controls.

---

## v0.6 — "Production Brain" (observability + cost)
**Goal:** run it like production — know what every query cost and where quality dropped.

### Tasks
- [x] Cost/latency accounting — aggregate `/metrics` + per-request token/cost/latency
- [x] **Per-stage tracing** *(`observability.Trace` — spans on the response `trace[]`; Langfuse = pluggable export sink, needs a cloud key)*
- [x] **Semantic cache** for repeated/similar questions *(`cache.py` — embedding-similarity, per-DB, LRU; verified cache hit skips the pipeline)*
- [x] **Model routing / cascade:** simple↔complex classifier + per-request model override *(`router.py`)*
- [ ] Dashboard / metrics page *(response now carries the data; UI panel + Langfuse export are the remaining external bits)*

### Concepts to learn
- [ ] LLMOps
- [ ] Observability / tracing
- [ ] Semantic caching (vs exact cache)
- [ ] Model routing & cascades
- [ ] Cost/latency optimization
- [ ] **Interview:** How do you monitor an LLM app? · Cut cost without losing quality? · Semantic vs normal cache?

---

## v0.7 — "Make vs Buy" (fine-tuning, decided by data)
**Goal:** prove whether a custom model beats prompting — with numbers.

### Tasks
- [ ] Collect logged `(question, correct-SQL)` pairs as training data
- [ ] LoRA fine-tune a small open model
- [ ] A/B vs prompted frontier model on the **same eval harness** (accuracy/latency/cost)
- [ ] Serve the winner (vLLM or hosted open-model endpoint)
- [ ] State the make-vs-buy verdict with numbers

### Concepts to learn
- [ ] Fine-tuning
- [ ] LoRA / PEFT
- [ ] Fine-tune vs RAG vs prompt decision framework
- [ ] Inference & serving
- [ ] **Interview:** When fine-tune vs RAG vs prompt? · What is LoRA/PEFT? · How did you know fine-tuning helped?

---

## v1.0 — "Open Platform" (MCP + polish)
**Goal:** make the engine a tool anything can drive; ship the public demo properly.

### Tasks
- [x] Expose QueryPilot as an **MCP server** with tools: `list_schema`, `nl_to_sql`, `run_safe_query` *(`mcp_tools.py` logic unit-tested; `mcp_server.py` FastMCP wrapper, SDK optional)*
- [ ] Public live demo + metrics page in the app *(external — needs hosting account)*
- [ ] README leading with a "Try it live" link at the top *(add once deployed)*

### Concepts to learn
- [ ] MCP (Model Context Protocol)
- [ ] Productization & API design for AI
- [ ] **Interview:** What is MCP & why does it matter? · How would others integrate your engine?

---

## Cross-cutting: Deployment & Monitoring (ongoing)
- [ ] Supabase Postgres (pgvector + RLS), Mumbai region
- [ ] Gemini/Groq keys as **secrets** (never in code)
- [ ] HF Spaces (Docker SDK) or Streamlit Cloud public URL
- [ ] Langfuse Cloud hobby tier
- [ ] GitHub Actions: eval harness on push + keep-warm cron ping
- [ ] Monitoring surface: quality (exec accuracy + drift), reliability (validity, repair success), cost/latency (tokens & ₹ per query/tenant, p50/p95, cache-hit), safety (blocked attacks), routing (% cheap vs escalated)

---

*North-star metric: trusted answers per week = queries that ran successfully AND passed safety + correctness checks.*
