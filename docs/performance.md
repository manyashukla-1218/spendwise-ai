# Performance and load testing

## 1. Local benchmark: measured results

This section records a local Windows benchmark using SQLite and one Uvicorn
process. These results are specific to this machine and configuration.

### Test configuration

- **Tool:** Locust (`loadtest/locustfile.py`)
- **Concurrent users:** 30
- **Spawn rate:** 10 users/second
- **Duration:** 45 seconds per measured run
- **Think time:** 0.2-1.0 seconds
- **Dataset:** 10,000 synthetic transactions for one tenant
- **Database:** SQLite
- **API server:** One Uvicorn process, without `--reload`
- **Redis:** Not configured
- **Celery:** Disabled
- **Log level:** WARNING
- **Rate limit:** 1,000,000 requests/minute for the benchmark
- **Warm-up:** One separate warm-up run, excluded from measured results
- **Measured runs:** Three runs using separate CSV prefixes (`run1`, `run2`,
  `run3`), executed consecutively.

The traffic mix is read-heavy dashboard usage: overview, categories, suppliers,
price variance, tail spend, trend, anomalies, paginated transactions, review
queue, uploads list, and health.

### Aggregate results

| Metric              | Run 1 | Run 2 | Run 3 |
| ------------------- | ----: | ----: | ----: |
| Requests            | 1,765 | 1,833 | 1,850 |
| Failures            |     0 |     0 |     0 |
| Median latency (ms) |    18 |    15 |    18 |
| p95 latency (ms)    |   120 |    86 |    72 |
| p99 latency (ms)    | 2,300 | 2,900 | 2,100 |
| Throughput (req/s)  |  42.1 |  42.3 |  43.6 |

The three runs recorded 5,448 requests and zero reported request failures.

### Observations

- Observed throughput was approximately 42-44 requests/second under this
  30-user workload and configured think time.
- Median latency ranged from 15-18 ms.
- p95 latency ranged from 72-120 ms.
- p99 latency remained substantially higher, between 2.1 and 2.9 seconds.
- The long-tail latency spikes need further investigation. Their root cause
  has not been established.
- The runs were executed consecutively, so differences between runs should
  not be interpreted as proof of a code-level performance improvement.

The observed throughput is not the server's maximum capacity or saturation
limit.

### Benchmark limitations

- This is a local Windows + SQLite benchmark, not a PostgreSQL or Redis
  production benchmark.
- Redis caching and Celery execution were not enabled in this configuration.
- Only one Uvicorn process was used.
- The workload covered one tenant and 10,000 synthetic transactions.
- No multi-worker scaling or production-hardware benchmark was performed.
- Zero reported request failures do not independently establish response
  correctness or production reliability.
- CPU and memory peak utilization were not measured reliably.
- The before/after effect of the two optimizations in Section 3 was measured
  only in the historical sandbox benchmark (Section 4). It was not measured on
  this local Windows machine, so the local results above must not be read as
  showing the effect of those optimizations.

## 2. Endpoint-level data (not reproduced here)

Locust generates endpoint-level CSV statistics locally for each run.
These generated CSV files are intentionally excluded from Git using
`loadtest/results/.gitignore`.

To reproduce the endpoint-level results, follow the benchmark instructions
in Section 5.

## 3. Performance optimizations

Two endpoint-level optimizations were introduced:

1. **Anomalies endpoint:** Cache the anomalies response per tenant, using the
   existing version-counter invalidation mechanism.
2. **Classification review endpoint:** Compute top-k category predictions
   for the entire review page with one batched `predict_proba` call using
   `top_k_batch`, instead of calling the classifier separately for each row.

These changes reduce repeated work. The historical sandbox measurements below
are kept separate from the local Windows benchmark.

## 4. Historical sandbox benchmark

The following measurements were recorded in an earlier 1-vCPU build sandbox.
They are historical results and must not be confused with the local Windows
benchmark above.

The sandbox ran the API, Locust, PostgreSQL, and Redis while sharing the same
CPU resources. Each configuration was run once.

| Endpoint                           | Before: median / p95 (ms) | After: median / p95 (ms) |
| ---------------------------------- | ------------------------: | -----------------------: |
| GET /analytics/anomalies           |                  58 / 250 |                    4 / 8 |
| GET /review/classifications        |                  22 / 200 |                   8 / 13 |
| GET /analytics/overview (cached)   |                    4 / 50 |                    3 / 8 |
| GET /analytics/categories (cached) |                    5 / 47 |                    4 / 9 |
| GET /analytics/transactions        |                    8 / 79 |                   7 / 15 |
| All requests                       |          6 / 88 (p99 270) |          4 / 10 (p99 49) |

Historical throughput was approximately 46 versus 48 requests/second.
These figures are not measurements from the local Windows machine.

## 5. Reproduce the local benchmark

### Install dependencies

Run from the project root:

```powershell
pip install -r requirements-loadtest.txt
```

### Start the API

Open a separate PowerShell terminal from the project root.

Set the benchmark environment variables and start the API:

```powershell
$env:RATE_LIMIT_PER_MINUTE="1000000"
$env:LOG_LEVEL="WARNING"
python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8001
```

Keep this terminal running while executing the benchmark.

The high rate limit is used only for this benchmark. The application default
is 120 requests per minute.

### Seed the dataset

Open another PowerShell terminal from the project root.

Run the seed script:

```powershell
python loadtest/seed.py --api-url http://127.0.0.1:8001
```

The script uploads the synthetic CSV asynchronously and waits for ingestion
to finish.

If the seed script reports that the dataset already exists, do not assume
that the previous ingestion completed successfully. Verify the transaction
count before continuing.

### Verify the dataset

Run:

```powershell
curl.exe -H "X-API-Key: demo-acme-key" http://127.0.0.1:8001/analytics/overview
```

Confirm that the response reports approximately 10,000 transactions for the
demo tenant before starting the load test.

### Run a warm-up

Run one separate warm-up using a different CSV prefix:

```powershell
python -m locust -f loadtest/locustfile.py --headless -u 30 -r 10 -t 45s --host http://127.0.0.1:8001 --csv loadtest/results/warmup
```

Do not include warm-up results in the measured results.

### Run the three measured tests

Execute the following commands consecutively. Use a separate CSV prefix for
each run so that the generated results do not overwrite one another.

**Run 1**

```powershell
python -m locust -f loadtest/locustfile.py --headless -u 30 -r 10 -t 45s --host http://127.0.0.1:8001 --csv loadtest/results/run1
```

**Run 2**

```powershell
python -m locust -f loadtest/locustfile.py --headless -u 30 -r 10 -t 45s --host http://127.0.0.1:8001 --csv loadtest/results/run2
```

**Run 3**

```powershell
python -m locust -f loadtest/locustfile.py --headless -u 30 -r 10 -t 45s --host http://127.0.0.1:8001 --csv loadtest/results/run3
```

### Summarize the results

After all three runs finish, execute:

```powershell
python scripts/summarize_loadtest.py
```

The script reads the generated Locust CSV files and prints a summary of the
available run statistics.

### Reproduction notes

- Run all commands from the project root.
- Keep the API running in its own terminal during warm-up and measured runs.
- Use the same dataset and API configuration for all three measured runs.
- The benchmark uses the `demo-acme-key` API key by default.
- Copilot requests are excluded unless `LOAD_INCLUDE_COPILOT=1` is set.
- The benchmark is read-heavy and does not measure asynchronous CSV ingestion
  performance through Celery.
- Generated Locust CSV files are local artifacts and are not committed to Git.
- Results can vary with machine load, background processes, and environment.
