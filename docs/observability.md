# Observability

## Logs (structured JSON, one object per line)
```json
{"ts": "2026-11-28T11:44:54.494+00:00", "level": "INFO", "logger": "spendwise.api", "msg": "request",
 "request_id": "demo-trace-1", "method": "POST", "path": "/uploads", "route": "/uploads", "status": 202,
 "duration_ms": 316.6, "tenant": "acme", "actor": "analyst@acme.demo"}
```
- Every response carries an `X-Request-ID` header (a client-supplied id is reused), so one request can be traced end to end.
- The API **and the Celery worker** log in the same format (`upload_started`, `upload_finished`, `upload_failed` with row counts and duration).
- Unhandled errors return `{"detail": "Internal server error", "request_id": "..."}`; the stack trace goes only to the log.
- Headers, request bodies, passwords, tokens and API keys are never logged (covered by a test).
- Settings: `LOG_LEVEL` (default INFO), `LOG_FORMAT=json|text`.

## Health endpoints
| Endpoint | Meaning |
|---|---|
| `GET /health/live` | The process is up (restart it if this fails). |
| `GET /health/ready` | Database and cache work; returns **503** otherwise (stop routing traffic). |

## Metrics (`GET /metrics`, Prometheus format)
| Metric | Type | Labels |
|---|---|---|
| `spendwise_http_requests_total` | counter | method, route (template, not raw path), status |
| `spendwise_http_request_duration_seconds` | histogram | method, route |
| `spendwise_login_attempts_total` | counter | result = success / failed / throttled |
| `spendwise_auth_failures_total` | counter | reason = invalid_credentials / bad_token / forbidden / rate_limited |
| `spendwise_copilot_requests_total` | counter | mode = llm / rule-based |
| `spendwise_uploads` | gauge | status = queued / processing / done / failed |
| `spendwise_upload_avg_duration_seconds` | gauge | |
| `spendwise_pending_classification_reviews`, `spendwise_anomalies` | gauge | tenant |

Job and review gauges are read from the database at scrape time, so they are correct even though the work runs in a separate worker process.
Security: set `METRICS_TOKEN` to require `Authorization: Bearer <token>`; with `APP_ENV=production` and no token the endpoint returns 404.

## Useful PromQL
```
# p95 latency per route (last 5 min)
histogram_quantile(0.95, sum by (le, route) (rate(spendwise_http_request_duration_seconds_bucket[5m])))
# 5xx error ratio
sum(rate(spendwise_http_requests_total{status=~"5.."}[5m])) / sum(rate(spendwise_http_requests_total[5m]))
# jobs stuck or failing
spendwise_uploads{status="failed"} > 0
# possible credential stuffing
sum(rate(spendwise_login_attempts_total{result=~"failed|throttled"}[5m]))
```
Suggested alerts: 5xx ratio > 2% for 5 min, p95 > 2 s, failed jobs > 0, `/health/ready` failing.

## Running Prometheus locally
`monitoring/prometheus.yml` is a ready scrape config (`prometheus --config.file=monitoring/prometheus.yml`). Grafana can use Prometheus as a data source.

## Verified vs not verified
Verified in tests and a live run (PostgreSQL + Redis + Celery): request IDs, JSON logs from API and worker, metric names/labels,
DB-backed job metrics, token-protected `/metrics`, readiness returning 503 when Redis is down.
Not verified: a running Prometheus/Grafana server scraping the endpoint.

## Known limitations
The request ID is not yet propagated into the Celery task logs; there is no distributed tracing (OpenTelemetry) or log shipping.
