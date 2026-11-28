"""Structured JSON logging with request IDs, and Prometheus metrics."""
import json
import logging
import sys
import time
from datetime import datetime, timezone

from prometheus_client import CONTENT_TYPE_LATEST, REGISTRY, Counter, Histogram, generate_latest
from prometheus_client.core import GaugeMetricFamily
from sqlalchemy import func

from . import config

# ------------------------------------------------------------------ logging
_STANDARD = set(logging.LogRecord("", 0, "", 0, "", (), None).__dict__) | {"message", "asctime", "fields"}


class JsonFormatter(logging.Formatter):
    """One JSON object per line: easy to search/aggregate (ELK, Loki, CloudWatch ...)."""

    def format(self, record: logging.LogRecord) -> str:
        out = {"ts": datetime.fromtimestamp(record.created, timezone.utc).isoformat(timespec="milliseconds"),
               "level": record.levelname, "logger": record.name, "msg": record.getMessage()}
        out.update(getattr(record, "fields", {}) or {})
        if record.exc_info:
            out["exception"] = self.formatException(record.exc_info)
        return json.dumps(out, default=str)


def setup_logging():
    root = logging.getLogger()
    root.setLevel(config.LOG_LEVEL.upper())
    for h in list(root.handlers):
        if getattr(h, "_spendwise", False):
            root.removeHandler(h)
    h = logging.StreamHandler(sys.stdout)
    h._spendwise = True
    h.setFormatter(JsonFormatter() if config.LOG_FORMAT == "json"
                   else logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
    root.addHandler(h)


def log_event(logger: logging.Logger, msg: str, level=logging.INFO, **fields):
    logger.log(level, msg, extra={"fields": fields})


# ------------------------------------------------------------------ metrics
HTTP_REQUESTS = Counter("spendwise_http_requests_total", "HTTP requests", ["method", "route", "status"])
HTTP_LATENCY = Histogram("spendwise_http_request_duration_seconds", "HTTP request latency", ["method", "route"],
                         buckets=(.005, .01, .025, .05, .1, .25, .5, 1, 2.5, 5, 10, 30))
LOGINS = Counter("spendwise_login_attempts_total", "Login attempts", ["result"])
AUTH_FAILURES = Counter("spendwise_auth_failures_total", "Rejected requests", ["reason"])
COPILOT = Counter("spendwise_copilot_requests_total", "Copilot questions", ["mode"])


class DbStatsCollector:
    """Job and review state read from the database at scrape time, so it is correct even when the work
    runs in a separate Celery worker process (which has its own memory)."""

    _cache = (0.0, [])

    def describe(self):
        return []          # "unchecked" collector: do not query the database when the collector is registered at import

    def collect(self):
        now = time.time()
        if now - self._cache[0] > 10:
            families, ok = self._query()
            if ok:             # never cache a failed read, so one bad scrape cannot hide data for 10 seconds
                DbStatsCollector._cache = (now, families)
            else:
                yield from families
                return
        yield from DbStatsCollector._cache[1]

    def _query(self):
        from .database import SessionLocal
        from .models import Transaction, Upload
        jobs = GaugeMetricFamily("spendwise_uploads", "Upload jobs by status", labels=["status"])
        dur = GaugeMetricFamily("spendwise_upload_avg_duration_seconds", "Average duration of finished jobs")
        pend = GaugeMetricFamily("spendwise_pending_classification_reviews", "Transactions awaiting review",
                                 labels=["tenant"])
        anom = GaugeMetricFamily("spendwise_anomalies", "Flagged anomalies", labels=["tenant"])
        ok = True
        try:
            with SessionLocal() as db:
                counts = dict(db.query(Upload.status, func.count()).group_by(Upload.status).all())
                for st in ("queued", "processing", "done", "failed"):
                    jobs.add_metric([st], counts.get(st, 0))
                dur.add_metric([], float(db.query(func.avg(Upload.duration_s)).filter(Upload.status == "done").scalar() or 0))
                for t, n in db.query(Transaction.tenant_id, func.count()).filter(
                        Transaction.review_status == "pending").group_by(Transaction.tenant_id).all():
                    pend.add_metric([t], n)
                for t, n in db.query(Transaction.tenant_id, func.count()).filter(
                        Transaction.is_anomaly.is_(True)).group_by(Transaction.tenant_id).all():
                    anom.add_metric([t], n)
        except Exception as e:  # noqa  (metrics must never break the app, but the failure must be visible)
            ok = False
            logging.getLogger("spendwise.metrics").warning("db_stats_collector_failed: %s", e)
        return [jobs, dur, pend, anom], ok


try:
    REGISTRY.register(DbStatsCollector())
except ValueError:  # already registered (module reloaded)
    pass


def render_metrics():
    return generate_latest(REGISTRY), CONTENT_TYPE_LATEST
