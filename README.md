# 📊 SpendWise AI

**AI-powered procurement spend intelligence: clean messy purchase data, resolve duplicate suppliers, classify spend with confidence scores, keep a human in the loop, and surface savings and anomalies.**

![Python](https://img.shields.io/badge/Python-3.12%20%7C%203.13-blue) ![FastAPI](https://img.shields.io/badge/FastAPI-backend-009688) ![scikit-learn](https://img.shields.io/badge/scikit--learn-ML-orange) ![PostgreSQL](https://img.shields.io/badge/PostgreSQL-ready-336791) ![Redis](https://img.shields.io/badge/Redis-cache%20%2B%20queue-red) ![CI](https://github.com/manyashukla-1218/spendwise-ai/actions/workflows/ci.yml/badge.svg)

> An independent educational project inspired by publicly described spend-analytics concepts (supplier normalization, AI classification, price variance, tail spend).
> **The demo data is synthetic. No real company data is used. A separate evaluation uses a public government dataset (see "Real-data evaluation"). The project is not affiliated with any commercial vendor.**

![Overview dashboard](docs/images/overview.png)
_Overview right after the first upload and supplier merges; the pending-review count (724) goes down as reviewers work through the queue._

---

## 🎯 The problem

Companies buy from hundreds of suppliers across many systems. The same supplier shows up as _"Alpha Technologies Pvt Ltd"_, _"ALPHA TECHNOLOGIES"_ and _"Alpha Technolgies Ltd"_, invoice descriptions are vague, and nobody can easily answer:
_Where is our money going? Are we paying different prices for the same item? Which invoices look wrong?_

SpendWise AI turns raw purchase CSVs into answers.

## ✨ Features

| Area                           | What it does                                                                                                                                                                                                  |
| ------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Async ingestion**            | Upload a CSV, get a job ID instantly, a background worker does the heavy lifting; status is trackable.                                                                                                        |
| **Idempotent uploads**         | The same file (SHA-256 per tenant) can never be imported twice.                                                                                                                                               |
| **Data cleaning**              | Validates columns, parses dates/numbers, rejects invalid rows, removes exact duplicates.                                                                                                                      |
| **Supplier entity resolution** | Normalized-name matching + RapidFuzz similarity + email domain. High similarity auto-merges; borderline pairs go to a human review queue.                                                                     |
| **AI spend classification**    | TF-IDF (word + character n-grams) + Logistic Regression with a **confidence score** for every prediction.                                                                                                     |
| **Human-in-the-loop**          | Low-confidence items go to a review queue; corrections are stored as feedback and used to **retrain** a tenant-specific model.                                                                                |
| **Price variance**             | Finds items bought from several suppliers at different prices and estimates savings potential.                                                                                                                |
| **Tail spend**                 | Finds the long tail of small suppliers (bottom 20% of spend) and categories to consolidate.                                                                                                                   |
| **Anomaly detection**          | Robust per-item z-score + Isolation Forest, with a readable reason for each flag. Vague descriptions ("Misc purchase") are excluded because they mix unrelated items.                                         |
| **Trend + projection**         | Monthly spend history and a simple 3-month linear projection.                                                                                                                                                 |
| **AI Copilot**                 | Natural-language questions answered through **validated, read-only analytics tools** (tool calling); the LLM never touches the database directly.                                                             |
| **Multi-tenancy & security**   | Tenant taken from the authenticated credential (JWT or hashed API key), every query filtered by `tenant_id`, three roles (viewer, analyst, admin), per-tenant rate limiting, audit logs with the acting user. |
| **Caching**                    | Redis cache-aside for analytics with a per-tenant version counter (in-memory fallback without Redis).                                                                                                         |

## 🖼️ Screenshots

**Upload & processing jobs** — async job finished: 10,000 rows loaded, 0 rejected, 2.76 s.
![Upload jobs](docs/images/upload-jobs.png)

**Human-in-the-loop review** — lowest-confidence transactions first (672 still pending after 11 corrections); the reviewer confirms or corrects the category.
![Review queue](docs/images/review-queue.png)

**Retraining from reviewer feedback** — a new tenant-specific model version (`acme-20261119123546`) is created from 11 corrections.
![Retrain](docs/images/review-retrain.png)

**Price variance & tail spend** — same item, different supplier prices, with an estimated savings potential.
![Savings](docs/images/savings.png)
![Savings and tail spend](docs/images/savings-tail.png)

**Anomalies** — 97 flagged transactions for the demo tenant.
![Anomalies](docs/images/anomalies.png)

**Model versions** — base model metrics and the retrained tenant version (hold-out accuracy 93.19%, macro-F1 0.9336, 11 feedback rows).
![Model](docs/images/model.png)

**Top suppliers** (after human-reviewed duplicate merging)
![Top suppliers](docs/images/top-suppliers.png)

**AI Copilot** — the table and the total (160,433,330.42) come straight from the `savings_opportunities` tool; `mode: llm` and the tools used are shown under every answer. Note: the sentence saying these suppliers "account for the bulk" of the spreads is the LLM's own wording; the five listed items are about 34% of the total estimated savings.
![Copilot](docs/images/copilot.png)

## 🏗️ Architecture

```mermaid
flowchart LR
  U[Analyst] --> D[Streamlit dashboard]
  D -->|REST + JWT / API key| A[FastAPI]
  A -->|enqueue job| R[(Redis: queue + cache)]
  R --> W[Celery worker]
  W --> P[(PostgreSQL / SQLite)]
  A --> P
  A <-->|cache + rate limit| R
  W --> ML[Clean > Supplier resolution > Classify > Anomaly detection]
  A --> C[Copilot: LLM calls validated analytics tools only]
```

**Pipeline for every upload:** `CSV → validate & clean → supplier resolution → classification (+confidence) → review routing → anomaly detection → store → cache invalidation`

### Key design decisions

| Decision                                                        | Why                                                                                            |
| --------------------------------------------------------------- | ---------------------------------------------------------------------------------------------- |
| Async ingestion (Celery + Redis)                                | A large CSV must not block an HTTP request; the user polls a job instead.                      |
| Idempotency (file hash + unique constraint)                     | Retries or double clicks can't create duplicate data.                                          |
| `tenant_id` on every table, tenant from the verified credential | One company can never read another's data (covered by tests; cross-tenant access returns 404). |
| Cache-aside + version counter                                   | Dashboards are read-heavy; any write bumps the version so stale cache is never served.         |
| Confidence threshold (0.60) + human review                      | AI handles easy cases, humans decide uncertain ones, and their corrections feed retraining.    |
| Tool-calling copilot instead of text-to-SQL                     | Answers come from computed results and the LLM has no direct database access.                  |
| Composite indexes on `(tenant_id, …)`                           | Match the real query patterns.                                                                 |
| Redis/Celery optional locally                                   | Runs on a laptop without Docker; Docker Compose runs the full stack.                           |

## 🧰 Tech stack

**Backend:** Python, FastAPI, SQLAlchemy · **Data/ML:** Pandas, NumPy, scikit-learn, RapidFuzz · **Storage:** PostgreSQL (SQLite for quick local runs) · **Queue/Cache:** Redis, Celery · **UI:** Streamlit · **AI:** any OpenAI-compatible API (tested with a free Groq key) · **Auth:** JWT (PyJWT), scrypt password hashing · **Migrations:** Alembic · **Observability:** Prometheus client · **Load testing:** Locust · **Testing/Infra:** Pytest, GitHub Actions CI, Docker Compose

## 🚀 Quick start (no Docker, about 5 minutes)

```powershell
# from the project root (the folder that contains requirements.txt)
pip install -r requirements.txt
python scripts/generate_data.py          # creates synthetic CSVs in data/generated/
python scripts/bootstrap.py              # trains the base classifier
python -m uvicorn backend.app.main:app --port 8000      # terminal 1  (API docs: http://localhost:8000/docs)
python -m streamlit run dashboard/app.py                # terminal 2  (http://localhost:8501)
```

Python: CI runs the test suite on 3.12 and the local Windows runs used 3.13 (the Docker image uses 3.11, see the Docker note below).

Then in the dashboard: sign in with a demo account (see the Security and access control section below) → **Upload & Jobs** → upload `data/generated/tenant_acme.csv`. Uploading needs the analyst or admin role.
Demo API keys (header `X-API-Key`; they act as admin keys and exist only when `SEED_DEMO=true`): `demo-acme-key`, `demo-nova-key`, `demo-orbit-key`

**CSV format** — required: `txn_date, supplier_name, description, quantity, unit_price`; optional: `supplier_email, item, amount`.

### Full stack with Docker (PostgreSQL + Redis + Celery worker)

```bash
docker compose up --build        # dashboard http://localhost:8501 , API docs http://localhost:8000/docs
```

Starts PostgreSQL 16, Redis 7, the API, a Celery worker and the dashboard (health-checked start order). Check `http://localhost:8000/health`: it should report `"cache": "redis", "queue": "celery"`.

**Verification status (honest):** the same stack (PostgreSQL 16 + Redis + Celery with 2 workers) was tested end-to-end _outside_ containers; the CI workflow builds the Docker image (`docker build`, passing), but `docker compose up` itself has not been executed yet and the image uses Python 3.11, which the test suite has not been run on. If something fails, check `docker compose logs <service>`.

### Copilot with a free LLM key

Create a file named `.env` in the project root (it is git-ignored, so the key is never uploaded):

```
LLM_API_KEY=your_key_here
```

It is loaded automatically for local runs and passed through by `docker compose`. (You can also set it per terminal with `$env:LLM_API_KEY="..."`.) Optional: `LLM_BASE_URL` / `LLM_MODEL` for other OpenAI-compatible providers; tested with a free Groq key. Without a key the copilot falls back to a rule-based router that calls the same tools. **Never commit API keys.**

## 🔐 Security and access control

Sign in with email + password (`POST /auth/login` returns a JWT, sent as `Authorization: Bearer <token>`) or use hashed API keys (`X-API-Key`, created by an admin and shown once). Passwords are stored as salted scrypt hashes, API keys only as SHA-256 hashes, and a user's role is re-read from the database on every request. Three roles are enforced on every data endpoint (login, the health endpoints and `/metrics` are separate), and sensitive actions are written to an audit log with the acting user or key.

| Role        | What it can do                                                                                                 |
| ----------- | -------------------------------------------------------------------------------------------------------------- |
| **viewer**  | Read analytics, upload jobs, review queues, supplier matches and model info                                    |
| **analyst** | Everything a viewer can, plus upload CSVs, correct classifications, merge/reject suppliers and use the copilot |
| **admin**   | Everything an analyst can, plus retrain the model, manage users and API keys, and read the audit log           |

Demo accounts (synthetic data, only when `SEED_DEMO=true`): `admin@acme.demo`, `analyst@acme.demo`, `viewer@acme.demo` (same pattern for `nova` and `orbit`), password `demo-pass-123`.

In production set `APP_ENV=production`, `SEED_DEMO=false` and a random `JWT_SECRET` of at least 32 characters (the app refuses to start otherwise), then create the first admin with `python scripts/create_admin.py`. Full model and production checklist: [`docs/security.md`](docs/security.md).

## 📡 Observability

Structured JSON logs with request IDs (API and worker), Prometheus metrics at `/metrics` (latency histograms, login/auth failures, job and review state) and liveness/readiness endpoints. Details, PromQL examples and alert ideas: [`docs/observability.md`](docs/observability.md).

## ⚡ Performance

A local load test (Locust, 30 simulated users, Windows, SQLite, one Uvicorn process, 10,000 synthetic transactions) ran three measured 45-second runs: 5,448 requests with 0 failures, median 15-18 ms, p95 72-120 ms and 42-44 requests/s. About 1% of requests took 2.1-2.9 s (p99) and the cause has not been determined. The throughput reflects the simulated users, not the server's maximum capacity. The effect of two optimizations (a cached anomalies endpoint and batched top-3 predictions) was measured only in an earlier Linux sandbox. Not measured: maximum capacity, CPU/RAM under load, Celery ingestion. Details and reproduction steps: [`docs/performance.md`](docs/performance.md).

## 🔌 API overview

Authenticate with `Authorization: Bearer <JWT>` or `X-API-Key`. "Minimum role" is the lowest role allowed.

| Method   | Endpoint                                                                  | Minimum role                             | Purpose                                                      |
| -------- | ------------------------------------------------------------------------- | ---------------------------------------- | ------------------------------------------------------------ |
| POST     | `/auth/login`                                                             | public                                   | Email + password, returns a JWT                              |
| GET      | `/auth/me`                                                                | any signed-in user                       | Current tenant and role                                      |
| GET/POST | `/auth/users`                                                             | admin                                    | List / create users                                          |
| POST     | `/auth/users/{id}/deactivate`                                             | admin                                    | Disable a user                                               |
| GET/POST | `/auth/api-keys`                                                          | admin                                    | List / create API keys (the key is shown once)               |
| DELETE   | `/auth/api-keys/{id}`                                                     | admin                                    | Revoke an API key                                            |
| GET      | `/auth/audit-logs`                                                        | admin                                    | Audit trail with the acting user                             |
| POST     | `/uploads`                                                                | analyst                                  | Upload a CSV (returns job id, idempotent)                    |
| GET      | `/uploads`, `/uploads/{id}`                                               | viewer                                   | Job list / status                                            |
| GET      | `/analytics/overview` · `categories` · `suppliers` · `trend`              | viewer                                   | Spend summaries                                              |
| GET      | `/analytics/price-variance` · `tail-spend` · `anomalies` · `transactions` | viewer                                   | Savings, tail, anomalies, paginated rows                     |
| GET      | `/review/classifications`                                                 | viewer                                   | Low-confidence review queue                                  |
| POST     | `/review/classifications/{txn_id}`                                        | analyst                                  | Submit a correction                                          |
| POST     | `/review/retrain`                                                         | admin                                    | Retrain the tenant model with feedback                       |
| GET      | `/review/suppliers`                                                       | viewer                                   | Suspected duplicate suppliers                                |
| POST     | `/review/suppliers/{id}/{approve\|reject}`                                | analyst                                  | Merge or reject a duplicate-supplier match                   |
| GET      | `/review/model`                                                           | viewer                                   | Model versions and metrics                                   |
| POST     | `/copilot`                                                                | analyst                                  | Ask a question in natural language                           |
| GET      | `/health`, `/health/live`, `/health/ready`                                | public                                   | Mode, liveness, readiness (503 if database or cache is down) |
| GET      | `/metrics`                                                                | public (token if `METRICS_TOKEN` is set) | Prometheus metrics                                           |

Interactive docs: `http://localhost:8000/docs`

## 📈 Measured results

Measured on my laptop (Windows, Python 3.13, SQLite, in-memory cache, single process) on **synthetic data** for the demo tenant "Acme Manufacturing" (10,000 rows):

| Metric                                                                      | Result                                                                                                                                                                                                                                                                  |
| --------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Classifier accuracy / macro-F1 (20% held-out set; 6,400 train / 1,600 test) | **93.2% / 0.933** (synthetic; see "Real-data evaluation" for real data)                                                                                                                                                                                                 |
| Transactions routed to human review (confidence < 0.60)                     | **~7%** (6.8%–7.5% across the three tenants)                                                                                                                                                                                                                            |
| End-to-end ingestion (clean → resolve → classify → anomaly → store)         | **10,000 rows in ~2.8 s** via the API job                                                                                                                                                                                                                               |
| Supplier resolution                                                         | 125 suppliers after automatic matching → **112 after 13 human-reviewed merges** (the generator created 112)                                                                                                                                                             |
| Anomalies flagged                                                           | **97** (~1% of rows)                                                                                                                                                                                                                                                    |
| Price-variance savings estimate                                             | **₹160.4 M** (≈9% of total spend; driven by the supplier price spread built into the synthetic data)                                                                                                                                                                    |
| Tail spend                                                                  | 66 of 112 suppliers (58.9%) account for 19.95% of spend                                                                                                                                                                                                                 |
| Retraining demo                                                             | 11 reviewer corrections → new model version, base hold-out accuracy 93.19% (macro-F1 0.9336); 0 pending items auto-resolved. Shows the feedback loop works end-to-end; it is not a claimed accuracy gain                                                                |
| Automated tests                                                             | **42 passing** (cleaning, name normalization, anomaly detection incl. vague-item exclusion, cache TTL handling, upload flow, idempotency, tenant isolation, review + retrain, copilot, Alembic migrations, authentication and RBAC, observability, performance helpers) |

Reproduce with `python -m pytest tests -q` and `python scripts/benchmark.py`.

## 🌍 Real-data evaluation

To check how the classifier behaves outside synthetic data, I evaluated the same TF-IDF + Logistic Regression approach on the public **California State Purchase Order Data 2012-2015** (data.ca.gov). The raw file is not in this repository (the portal lists no license); `scripts/profile_real.py` and `scripts/eval_real.py` reproduce the numbers from a locally downloaded copy placed in `data/real/`.

**Setup:** label = 2-digit UNSPSC segment; text = item name + description; exact duplicate texts removed (343,484 labelled rows, 231,496 after dedupe); segments with fewer than 1,000 rows grouped into "other" (47 classes); random sample of 60,000, 80/20 split (48,000 train / 12,000 test).

| Metric                               | Synthetic data | Real data (California PO) |
| ------------------------------------ | -------------: | ------------------------: |
| Accuracy                             |          93.2% |                 **61.5%** |
| Macro-F1                             |          0.933 |                 **0.531** |
| Expected calibration error (10 bins) |   not measured |                 **0.059** |

| Confidence threshold | Auto-accepted share | Accuracy on auto-accepted |
| -------------------: | ------------------: | ------------------------: |
|                 0.40 |               68.0% |                     74.5% |
|             **0.60** |           **47.9%** |                 **81.5%** |
|                 0.80 |               29.3% |                     87.8% |

**What this shows:** the synthetic numbers are optimistic. On real, noisy descriptions about half of the items would go to human review at the 0.60 threshold, and even auto-accepted items are about 18% wrong, so human-in-the-loop review is needed rather than optional. Confidence is reasonably calibrated (ECE 0.059), so the threshold is meaningful.

**TF-IDF vs sentence embeddings** (smaller 20,000-row sample, 16,000 train / 4,000 test, same split for all three; `scripts/eval_real_embeddings.py`):

| Model                                | Accuracy | Macro-F1 |   ECE | Auto-accepted at 0.60 | Accuracy on auto-accepted |
| ------------------------------------ | -------: | -------: | ----: | --------------------: | ------------------------: |
| TF-IDF                               |    56.3% |    0.474 | 0.070 |                 37.9% |                     82.7% |
| MiniLM embeddings (all-MiniLM-L6-v2) |    52.0% |    0.419 | 0.018 |                 38.7% |                     77.7% |
| TF-IDF + embeddings                  |    57.7% |    0.489 | 0.032 |                 49.9% |                     77.7% |

Embeddings alone did not beat TF-IDF on these short, keyword-like descriptions. Combining them gave a small gain (+1.4 points accuracy) that is within the noise of a single 4,000-row test split, and embedding the 20,000 texts took about 6.5 minutes on a laptop CPU versus under a minute for TF-IDF. I therefore kept TF-IDF in the product. This script is optional and needs `pip install sentence-transformers` (not in `requirements.txt`, because it pulls in PyTorch). Raw numbers: `docs/ml-real-embeddings.json`.

**Experiment tracking:** all four evaluation runs are logged to a local MLflow store with `python scripts/log_mlflow.py` (needs `pip install mlflow`, not in `requirements.txt`). The script records the already-measured results from `docs/*.json`; it does not retrain. The runs use different sample sizes (60,000 vs 20,000 rows), so compare numbers only within the same sample size. View them with `python -m mlflow ui --backend-store-uri sqlite:///mlflow.db`.

![MLflow runs](docs/images/mlflow-runs.png)

**Limits:** one random split, one 60,000-row sample, no tuning; labels are noisy (for purchase orders with several UNSPSC codes only the first is used); results are specific to this dataset and the segment-level label set. Raw numbers: `docs/ml-real-results.json`.

### Full-stack validation (PostgreSQL 16 + Redis + Celery, build sandbox on Linux)

Run outside containers with 2 Celery workers, using the same code and settings as the Docker setup:

| Check                                               | Result                                                                                  |
| --------------------------------------------------- | --------------------------------------------------------------------------------------- |
| Two tenants uploading at once (10,000 + 8,000 rows) | both jobs `done`, processed in parallel in ~5.9 s wall time                             |
| Duplicate upload of the same file                   | detected, not re-processed                                                              |
| Tenant isolation                                    | other tenants see 0 rows; cross-tenant job lookup returns 404                           |
| Redis cache-aside (price-variance analytics)        | ~93 ms first call → ~5 ms cached                                                        |
| Rate limiting (120 requests / minute / tenant)      | requests above the limit get HTTP 429                                                   |
| Human review → retrain → supplier merge             | all succeeded                                                                           |
| Bug found only on real Redis/Postgres               | Redis rejects `SET … EX 0`; fixed (`ttl=0` now means "no expiry") and covered by a test |

## ⚠️ Honest limitations

- The demo data is synthetic and templated, so the 93.2% figure is **optimistic**; on real public purchase orders the same model reached 61.5% accuracy (see "Real-data evaluation"). Auto-accepted predictions are ~100% correct on synthetic data only because those descriptions are easy.
- Vague descriptions ("Misc purchase") get low confidence by design and always land in the review queue; the demo's correct answer for them is random label noise.
- Anomaly **precision/recall is not measured** (no labelled anomalies).
- Price-variance savings are an **estimate** that assumes comparable quality and terms.
- The Copilot explains tool results, but an LLM can occasionally add a claim the tool output does not state (I saw this during testing, e.g. "account for the bulk of the spreads" when the listed items were ~34% of total savings). The "Data used for this answer" panel shows the exact source data.
- The forecast is a simple linear trend, not a tuned time-series model.
- Load-test results come from a local SQLite, single-process run; maximum capacity, CPU/RAM under load and Celery ingestion were not measured (see [`docs/performance.md`](docs/performance.md)).
- Not implemented: RAG, embedding-based supplier matching, PostgreSQL row-level security, MFA/SSO and refresh tokens, public deployment.

## 🗺️ Roadmap

Detailed plan to production-style (CI, migrations, auth/RBAC, observability, load tests, ML rigor): [`docs/production-roadmap.md`](docs/production-roadmap.md)

- [x] CI pipeline (GitHub Actions: lint, tests on PostgreSQL + Redis, Docker image build)
- [x] Alembic schema migrations
- [x] RBAC (viewer / analyst / admin) with an audit trail that records the acting user
- [x] Structured logging, request IDs and Prometheus metrics
- [x] Load test with documented results (local, SQLite)
- [x] Evaluation on a public procurement dataset (California PO 2012-2015) with a calibration check (ECE)
- [x] ML rigor: public-dataset evaluation, calibration check (ECE), embeddings comparison, MLflow experiment tracking
- [x] Embedding comparison on real data (no clear gain over TF-IDF; kept TF-IDF)
- [ ] Embedding-based supplier matching (compare against RapidFuzz with measured metrics)
- [ ] PostgreSQL row-level security
- [ ] RAG over procurement policy documents
- [ ] Proper time-series forecasting
- [ ] Public deployment

## 📁 Project structure

```
spendwise-ai/
├── .github/workflows/ci.yml   CI: lint, tests on PostgreSQL + Redis, Docker image build
├── backend/app/
│   ├── api/          auth, uploads, analytics, review, copilot routes
│   ├── services/     cleaning, normalization, classification, anomaly, analytics, pipeline, copilot
│   ├── workers/      Celery app and tasks
│   ├── models.py     database schema (tenant_id on every business table)
│   ├── timeutil.py   UTC timestamp helper
│   ├── security.py   password and API-key hashing, JWT
│   ├── deps.py       authentication, role checks (RBAC), rate limiting
│   ├── audit.py      audit-log helper
│   ├── observability.py   JSON logging and Prometheus metrics
│   ├── cache.py      Redis cache with in-memory fallback
│   └── main.py       FastAPI app, request middleware, health and metrics endpoints
├── dashboard/app.py  Streamlit UI (sign-in, role-aware)
├── loadtest/         Locust scenario and data seed script
├── migrations/       Alembic schema migrations
├── monitoring/       Prometheus scrape config
├── scripts/          generate_data.py · bootstrap.py · benchmark.py · create_admin.py · summarize_loadtest.py · eval_real.py · eval_real_embeddings.py · profile_real.py · log_mlflow.py
├── tests/            pytest suite (42 tests)
├── docs/             architecture · security · observability · performance · production-roadmap · ml-real-results.json · ml-real-embeddings.json · images/
├── docker-compose.yml · Dockerfile · alembic.ini · requirements.txt · requirements-loadtest.txt
├── data/generated/   synthetic CSVs (created by generate_data.py)
└── data/real/        (git-ignored) public dataset downloaded locally for eval_real.py
```

## 🗄️ Database

`tenants` · `users` (hashed passwords, role) · `api_keys` (hashed) · `uploads` (unique tenant + file hash) · `suppliers` · `supplier_matches` · `transactions` (indexed on tenant + category / supplier / review status / date) · `feedback` · `model_versions` · `audit_logs` (with the acting user)

The schema is versioned with Alembic (`migrations/`) and applied automatically on start-up. After changing `models.py`, run `python -m alembic revision --autogenerate -m "describe change"`; a test fails if models and migrations drift apart.

## 📄 License & data note

Educational portfolio project. The demo data is generated by `scripts/generate_data.py`. The real-data evaluation uses the public California Purchase Order Data (data.ca.gov), which is downloaded locally, not redistributed here, and whose portal lists no license. No proprietary or customer data is included.
