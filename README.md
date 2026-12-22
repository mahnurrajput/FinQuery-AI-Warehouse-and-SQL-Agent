<div align="center">

# FinQuery

### Ask a 13.5-million-row financial data warehouse anything — in plain English.

**A production-style PostgreSQL warehouse, a live KPI dashboard, and a self-correcting SQL agent that validates every query before it touches the database.**

[![PostgreSQL](https://img.shields.io/badge/PostgreSQL_18-Azure_Flexible_Server-336791?style=for-the-badge&logo=postgresql&logoColor=white)](https://www.postgresql.org/)
[![LangGraph](https://img.shields.io/badge/LangGraph-Agent_Graph-1C3C3C?style=for-the-badge&logo=chainlink&logoColor=white)](https://www.langchain.com/langgraph)
[![LangSmith](https://img.shields.io/badge/LangSmith-Tracing_&_Eval-FF6B35?style=for-the-badge)](https://smith.langchain.com/)
[![Streamlit](https://img.shields.io/badge/Streamlit-Live_Dashboard-FF4B4B?style=for-the-badge&logo=streamlit&logoColor=white)](https://streamlit.io/)

**`13.5M` transactions · `10` years · `8` dimensions · `5` precomputed cubes · `0` write permissions**

</div>

---

## What this is

Most "chat with your database" demos are a prompt and a prayer: an LLM writes SQL, the SQL runs, and nobody checks anything in between.

**FinQuery is the version that takes the problem seriously.**

Every generated query is parsed into a syntax tree and inspected before execution. Queries that write, touch forbidden schemas, reach for personal data, or omit a row limit are rejected outright — and the rejection is fed *back* to the model as context for a corrected attempt. The database role underneath has no write permission at all, so the validator is the first line of defence and not the only one.

And because a query can run perfectly and still answer the *wrong question* — the failure mode that error-driven retry loops are structurally blind to — the agent graph puts a verifier between execution and the answer. *(Stage 2; see the build status below.)*

<table>
<tr>
<td width="50%" valign="top">

### 📊 Dashboard
Five live KPI charts served straight from precomputed MOLAP cubes.

**Zero LLM calls.** Fixed, pre-written SQL. Predictable latency, deterministic output, and never one bad model call away from breaking.

</td>
<td width="50%" valign="top">

### 🤖 Ask AI
A LangGraph agent that routes the question, explores the schema with real tools, writes SQL, validates it, runs it read-only, checks its own answer, and retries on failure.

**Bounded, traced, and evaluated.**

</td>
</tr>
</table>

---

## Architecture

```mermaid
flowchart TD
    U[Browser] --> UI[Streamlit]
    UI --> DASH[Dashboard tab]
    UI --> ASK[Ask AI tab]

    DASH --> Q[queries.py — fixed SQL]
    ASK --> AG[agent/graph.py — LangGraph]

    Q --> PG[(Azure PostgreSQL 18<br/>dw_etl + molap<br/>read-only role)]
    AG --> PG

    AG -.every run traced.-> LS[LangSmith]

    style DASH fill:#FF4B4B,color:#fff
    style ASK fill:#1C3C3C,color:#fff
    style PG fill:#336791,color:#fff
    style LS fill:#FF6B35,color:#fff
```

Two deliberately separate paths. The dashboard never calls a model; the agent never serves a fixed KPI.

### The agent graph

```mermaid
flowchart TD
    S([question]) --> ROUTER{router}

    ROUTER -->|out of scope| REFUSE[refuse<br/>with a reason]
    ROUTER -->|precomputed| GEN[generate SQL]
    ROUTER -->|needs warehouse| EXP[explore schema<br/>list · describe · sample]

    EXP --> GEN
    GEN --> VAL{validate<br/>sqlglot AST}

    GEN -->|cannot answer| REFUSE
    GEN -->|providers exhausted| GIVEUP[explain failure]

    VAL -->|rejected| RETRY{retry budget}
    VAL -->|safe| EXEC{execute<br/>read-only · 60s cap}

    EXEC -->|database error| RETRY
    EXEC -->|rows| VER{verify<br/>do these answer it?}

    VER -->|no| RETRY
    VER -->|yes| FMT[format answer]

    RETRY -->|budget remains| GEN
    RETRY -->|exhausted| GIVEUP

    FMT --> E([answer · SQL · chart])
    REFUSE --> E
    GIVEUP --> E

    style VAL fill:#2d6a4f,color:#fff
    style EXEC fill:#336791,color:#fff
    style VER fill:#6a4c93,color:#fff
    style RETRY fill:#b5651d,color:#fff
    style REFUSE fill:#8b1e3f,color:#fff
    style GIVEUP fill:#8b1e3f,color:#fff
```

**Every node is load-bearing.** Remove the router and out-of-scope questions get confident hallucinations. Remove the explorer and column values must be hardcoded until they drift from the data. Remove the verifier and a query that runs but answers the wrong question is returned as correct.

Three failure classes share **one retry budget of two**. `CANNOT_ANSWER`, provider exhaustion, out-of-scope and statement timeouts are terminal — they never burn a retry.

---

## Build status

| Stage | Scope | Status |
|:---|:---|:---|
| **Warehouse** | Star schema, ETL, MOLAP cubes, indexing, partitioning, read-only role, Azure deployment | ✅ **Complete** |
| **Stage 0 — Foundation** | Repo cleanup, `statement_timeout`, MOLAP volume thresholds, transactional refresh script, pinned dependencies | ✅ **Complete** |
| **Stage 1 — Minimal agent** | Executor, formatter, reduced graph, Ask AI tab rewrite, containerised deploy, CI/CD, cost controls | ✅ **Complete** — live on Azure Container Apps |
| **Stage 2 — Full agent + eval** | Router, schema explorer, verifier, LangSmith tracing, three-way ablation | ⏳ Planned |
| **Stage 4 — Presentation** | Final docs, graph render, evaluation write-up | ⏳ Planned |

### Component detail

| Component | File | Status |
|:---|:---|:---|
| Star schema · ETL · MOLAP · indexes · partitions | `SQL/01` – `SQL/04` | ✅ |
| Read-only role (`finquery_readonly`) | `SQL/06_security/` | ✅ |
| Config · engine · `run_query` · `health_check` | `app/config.py` `app/db.py` | ✅ |
| Dashboard — 5 Plotly charts | `app/dashboard.py` `app/queries.py` | ✅ |
| Schema context · rules · few-shot examples | `app/schema_context.py` | ✅ |
| SQL generator — error-aware retry prompts | `app/agent/generator.py` | ✅ |
| **SQL validator — sqlglot AST, 51 offline tests** | `app/agent/validator.py` | ✅ |
| Column denylist on the validator | `app/agent/validator.py` | ✅ |
| Multi-provider LLM failover + per-attempt logging | `app/llm_fallback.py` | ✅ |
| MOLAP refresh script | `scripts/refresh_molap.py` | ✅ |
| Query executor — timeouts reported separately, never retried | `app/agent/executor.py` | ✅ |
| Answer formatter — text + bar chart | `app/agent/formatter.py` | ✅ |
| Agent graph — generate → validate → execute → format, shared retry budget | `app/agent/graph.py` | ✅ |
| Ask AI tab wired to the agent | `app/ask_ai.py` | ✅ |
| Table output for multi-row answers | `app/ask_ai.py` | ⏳ |
| Router · schema-explorer tools · verifier | `app/agent/` | ⏳ |
| LangSmith tracing · 30-question ablation | `scripts/run_eval.py` | ⏳ |
| Container image · Azure Container Apps · CI/CD pipeline | `Dockerfile` `.github/workflows/ci.yml` | ✅ |
| Scheduled MOLAP refresh job (Azure Container Apps Job) | `scripts/refresh_molap.py` | ✅ |
| Per-component config validation — app vs. privileged job | `app/env.py` `app/refresh_config.py` | ✅ |
| Cost controls — daily call cap, bounded fallback chain | `app/llm_fallback.py` | ✅ |

---

## The data warehouse

A Kimball star schema loaded by a pure-SQL pipeline: `staging → etl → dw_etl`.

| Table | Grain | Highlights |
|:---|:---|:---|
| `fact_transactions` | One transaction | ~13.5M rows · amount, fraud label, chip usage, error type |
| `dim_date` | One calendar day | Year, quarter, month, weekday, weekend flag |
| `dim_customer` | One customer | Demographics, income, credit score |
| `dim_card` | One card | Brand, type, limit, expiry, dark-web flag |
| `dim_merchant` | One merchant chain | Identity only — **deliberately not a location** |
| `dim_location` | One city/state/zip | Conformed, reusable |
| `dim_mcc` | One category code | Merchant category descriptions |
| `dim_error` | One error label set | Supports multi-label values |

Every dimension carries an unknown-member row at key `-1`, so facts with unmatched dimensions load rather than vanish.

### 🔍 The bug that produced plausible wrong numbers

> `merchant_id` **looks** like a storefront identifier. It isn't.

An audit of the source data found that **21.6% of merchant IDs span multiple cities — and one spans 2,579.** It is a brand/chain key.

The original model used `dim_merchant` as the location key. That silently collapsed every city- and state-level aggregation onto one arbitrary location per chain. Nothing errored. Nothing looked broken. The dashboards simply reported numbers that were wrong.

**The fix:** a conformed `dim_location` dimension at city/state/zip grain, with `dim_merchant` reduced to a pure identity table, and both affected MOLAP cubes repointed.

This is the class of bug that does not announce itself — it has to be looked for.

### Performance engineering

Measured with `EXPLAIN (ANALYZE, BUFFERS)` against the full dataset:

| Optimisation | Query | Result |
|:---|:---|:---|
| **Partial index** on `fraud_label = TRUE` | Fraud transaction count | **5.5 ms** — index-only scan, zero heap fetches |
| **Materialized view** + unique index | Monthly fraud summary for one state | **577 ms → 2.1 ms** |
| **Range partitioning** by year (2010–2019 + DEFAULT) | Full-year aggregate | **481 ms → 281 ms** via partition pruning |
| **B-tree indexes** on every foreign key | Dimension-filtered joins | Nested-loop and bitmap plans replace sequential scans |

Partitioning was validated on a benchmark copy of the fact table — the measurement is the deliverable, so the duplicate table is dropped from the deployed database.

### MOLAP cubes

Five precomputed summary tables in the `molap` schema power the dashboard with no joins at read time:

`molap_monthly_transactions` · `molap_top_customers` · `molap_fraud_by_state` · `molap_card_brand_performance` · `molap_transactions_by_city`

---

## Safety model

Defence in depth, with the weakest assumption made explicit at every layer.

| Layer | Control | |
|:---|:---|:--|
| **1 — Parser** | Every query parsed to a sqlglot AST. Single statement, SELECT-only, no DDL/DML/admin/locking nodes anywhere in the tree. | ✅ |
| **2 — Allowlist** | Tables must be schema-qualified to `dw_etl` or `molap`. No catalog prefixes, no table functions. | ✅ |
| **3 — Function blocklist** | File access, sleep, process control, sequences and settings functions rejected. | ✅ |
| **4 — Column denylist** | Addresses, coordinates, income, debt and credit scores unreachable, and absent from the model's schema context. | ✅ |
| **5 — Row cap** | A `LIMIT` is enforced on every query and injected when missing. Maximum 1,000 rows. | ✅ |
| **6 — Statement timeout** | 60-second cap at the database role level — SQLAlchemy has none of its own. A timed-out query ends the request with a clear message instead of being retried. | ✅ |
| **7 — Database role** | `finquery_readonly` holds `SELECT` and nothing else. Writes fail at the database even if every layer above were bypassed. | ✅ |

**Fail-closed by design:** a query that cannot be parsed or confirmed safe is rejected, never passed through. The validated SQL is *regenerated from the inspected syntax tree*, so the query that gets checked is provably the query that runs.

Backed by **51 offline validator tests** that need no model calls and no database connection — fast enough that they gate every push in CI.

---

## Evaluation *(Stage 2)*

Thirty questions, three configurations, result-set comparison — not string matching against an expected query, because many correct formulations exist per question.

| Version | Configuration |
|:---|:---|
| **V1** | Single prompt → SQL → execute *(baseline)* |
| **V2** | Full graph, verifier off |
| **V3** | Full graph, verifier on |

Reported as **counts out of 30**, split into two distinct measures — *executable-query rate* (where retries help) and *answer accuracy* (where the verifier helps) — because they measure different things, plus three failure cases analysed in full.

The dataset deliberately includes 5 out-of-scope questions that **must** be refused, 4 engineered to break the first attempt, and 3 whose correct answer is genuinely empty.

> Results land in `docs/EVALUATION.md` with public LangSmith trace links.

---

## Tech stack

| Layer | Technology |
|:---|:---|
| **Database** | PostgreSQL 18 · Azure Database for PostgreSQL Flexible Server |
| **Modelling** | Kimball star schema, conformed dimensions, unknown-member handling |
| **ETL** | Pure SQL (`staging → etl → dw_etl`) |
| **OLAP** | MOLAP summary tables, materialized views, range partitioning, partial indexes |
| **Orchestration** | LangGraph (agent graph) · LangChain (prompts, model calls) |
| **LLM** | Google Gemini (primary) · Groq (fallback) — with automatic provider failover |
| **Validation** | sqlglot AST inspection + read-only database role |
| **Observability** | LangSmith — tracing, datasets, evaluators |
| **UI** | Streamlit · Plotly |
| **Deployment** | Docker image built in GitHub Actions · published to Docker Hub · Azure Container Apps (scale-to-zero) |

### Deliberately not included

Stating what was evaluated and declined, with reasons:

| Excluded | Why |
|:---|:---|
| **Vector database / RAG** | The entire schema is 8 tables and ~60 columns — it fits in a prompt with room to spare. Retrieval over a corpus that small is decoration. |
| **FastAPI / separate backend** | One UI, one consumer. An HTTP hop between two of your own modules adds a deploy surface and no capability. The agent package is framework-free, so an API remains a day's work. |
| **Fine-tuning** | No training-data advantage. Prompting plus tools solves this problem. |
| **Airflow / dbt / Spark** | Batch size doesn't justify an orchestrator; a scheduled container job covers refresh. |

---

## Repository

```text
FinQuery/
├── SQL/
│   ├── 01_schema/          Star schema — 8 dimensions + fact
│   ├── 02_etl/             staging → etl → dw_etl
│   ├── 03_molap/           5 precomputed KPI cubes
│   ├── 04_indexing_partioning/   Indexes, matview, range partitions
│   ├── 05_olap_queries/    Analytics queries
│   ├── 06_security/        Read-only role
│   └── docs/               Schema diagram, modelling rationale
│
├── app/
│   ├── app.py              Thin orchestration — sidebar + tabs
│   ├── config.py           App env vars — read-only role + LLM keys
│   ├── env.py errors.py    Shared env loading/validation, ConfigError
│   ├── refresh_config.py   Privileged env vars — refresh job only
│   ├── db.py               Engine, query execution
│   ├── queries.py          Named MOLAP reads
│   ├── dashboard.py        Dashboard tab — 5 Plotly charts
│   ├── ask_ai.py           Ask AI tab
│   ├── schema_context.py   Schema description + few-shot examples
│   ├── llm_fallback.py     Multi-provider failover
│   └── agent/              LangGraph agent
│       ├── state.py        Shared state passed between nodes
│       ├── generator.py    Question → SQL
│       ├── validator.py    Parser-based safety checks
│       ├── executor.py     Runs validated SQL read-only
│       ├── formatter.py    Rows → plain-English answer + chart
│       └── graph.py        Wiring and retry policy
│
├── scripts/                Connection check, validator tests, MOLAP refresh, eval
├── tests/eval/             30-question evaluation dataset
├── .github/workflows/      CI — lint, test, build image, deploy
├── Dockerfile              Container image (built in CI, never locally)
└── main.py                 Streamlit entrypoint
```

Raw data, backups and comparison artifacts are kept local and excluded via `.gitignore`.

---

## Running it

**Requires:** PostgreSQL 18 · Python 3.13

```bash
# 1 — Load the warehouse, in order
psql -f SQL/01_schema/schema.sql
psql -f SQL/02_etl/etl.sql
psql -f SQL/03_molap/molap_tables.sql
psql -f SQL/04_indexing_partioning/indexing_partitioning.sql

# 2 — Create the read-only role (set a password in the file first)
psql -f SQL/06_security/create_readonly_role.sql

# 3 — Run the app
pip install -r requirements.txt
streamlit run main.py
```

Create a `.env` from `.env.example`:

```env
DB_HOST=...            # Azure Flexible Server hostname
DB_PORT=5432
DB_NAME=finquery_dw_ai
DB_USER=finquery_readonly
DB_PASSWORD=...

GOOGLE_API_KEY=...     # Gemini
GROQ_API_KEY=...       # optional fallback provider

MOLAP_REFRESH_DB_USER=...      # privileged role — MOLAP refresh only
MOLAP_REFRESH_DB_PASSWORD=...  # never used by the application

DAILY_LLM_CALL_CAP=200         # optional — provider calls per UTC day
```

SSL is required on all connections. The application role has `SELECT` only — the privileged credentials are used exclusively by the MOLAP refresh job.

---

## Data source

[CaixaBank Tech — 2024 AI Hackathon](https://www.kaggle.com/) financial transactions dataset: ~13.5M transactions spanning 2010–2019, with customer demographics, card metadata, merchant category codes and fraud labels.

Synthetic data. No real customer information is present.

---

<div align="center">

**Built as a portfolio project.** Dataset credit: CaixaBank Tech, 2024 AI Hackathon.

</div>
