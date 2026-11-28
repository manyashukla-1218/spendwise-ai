import logging
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Header, Request, Response
from fastapi.responses import JSONResponse
from sqlalchemy import text

from . import config
from .api import analytics, auth, copilot, review, uploads
from .cache import cache
from .database import SessionLocal, init_db
from .observability import HTTP_LATENCY, HTTP_REQUESTS, log_event, render_metrics, setup_logging

setup_logging()
logger = logging.getLogger("spendwise.api")


@asynccontextmanager
async def lifespan(app: FastAPI):
    config.validate_security()
    config.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    init_db()
    log_event(logger, "startup", env=config.APP_ENV, queue="celery" if config.USE_CELERY else "background-tasks",
              cache=cache.kind)
    yield


app = FastAPI(title="SpendWise AI", version="1.0", lifespan=lifespan,
              description="Procurement spend intelligence: supplier resolution, AI classification, "
                          "anomaly detection, human review loop and an analytics copilot.")


@app.middleware("http")
async def observe(request: Request, call_next):
    """Request ID + one structured log line + metrics for every request (never logs headers, bodies or secrets)."""
    rid = (request.headers.get("x-request-id") or "")[:64] or uuid.uuid4().hex[:16]
    request.state.request_id = rid
    start = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:  # noqa  (anything unhandled becomes a clean 500 with the request id, details only in the log)
        logger.exception("unhandled_error", extra={"fields": {"request_id": rid, "method": request.method,
                                                              "path": request.url.path}})
        response = JSONResponse({"detail": "Internal server error", "request_id": rid}, status_code=500)
    duration = time.perf_counter() - start
    route = request.scope.get("route")
    route_path = route.path if route else "unmatched"          # route template, so metrics have low cardinality
    if route_path != "/metrics":
        HTTP_REQUESTS.labels(request.method, route_path, str(response.status_code)).inc()
        HTTP_LATENCY.labels(request.method, route_path).observe(duration)
    level = logging.ERROR if response.status_code >= 500 else logging.INFO
    log_event(logger, "request", level, request_id=rid, method=request.method, path=request.url.path,
              route=route_path, status=response.status_code, duration_ms=round(duration * 1000, 1),
              tenant=getattr(request.state, "tenant_id", None), actor=getattr(request.state, "actor", None))
    response.headers["X-Request-ID"] = rid
    return response


for r in (auth.router, uploads.router, analytics.router, review.router, copilot.router):
    app.include_router(r)


@app.get("/health", tags=["system"])
def health():
    return {"status": "ok", "cache": cache.kind, "queue": "celery" if config.USE_CELERY else "background-tasks"}


@app.get("/health/live", tags=["system"])
def live():
    """Liveness: the process is up (orchestrators restart the container if this fails)."""
    return {"status": "alive"}


@app.get("/health/ready", tags=["system"])
def ready(response: Response):
    """Readiness: dependencies work (the load balancer stops sending traffic if this returns 503)."""
    checks = {}
    try:
        with SessionLocal() as db:
            db.execute(text("select 1"))
        checks["database"] = True
    except Exception:  # noqa
        checks["database"] = False
    checks["cache"] = cache.healthy()
    ok = all(checks.values())
    response.status_code = 200 if ok else 503
    return {"status": "ready" if ok else "unavailable", "checks": checks}


@app.get("/metrics", include_in_schema=False)
def metrics(authorization: str = Header(default="")):
    """Prometheus metrics. With METRICS_TOKEN set a bearer token is required; in production it is disabled without one."""
    if config.METRICS_TOKEN:
        if authorization != f"Bearer {config.METRICS_TOKEN}":
            return JSONResponse({"detail": "Unauthorized"}, status_code=401)
    elif config.APP_ENV == "production":
        return JSONResponse({"detail": "Not found"}, status_code=404)
    body, content_type = render_metrics()
    return Response(body, media_type=content_type)
