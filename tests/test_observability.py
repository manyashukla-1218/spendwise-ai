import json
import logging

from backend.app import config
from backend.app.main import app
from backend.app.observability import JsonFormatter

H = {"X-API-Key": "demo-acme-key"}


def test_request_id_is_generated_and_echoed(client):
    r = client.get("/health")
    assert len(r.headers["x-request-id"]) >= 8
    r2 = client.get("/health", headers={"X-Request-ID": "trace-abc-123"})
    assert r2.headers["x-request-id"] == "trace-abc-123"


def test_metrics_use_route_templates_not_raw_paths(client):
    client.get("/uploads/987654", headers=H)                      # 404, but must be counted under the template
    body = client.get("/metrics").text
    assert 'route="/uploads/{upload_id}"' in body and "987654" not in body
    assert "spendwise_http_requests_total" in body and "spendwise_http_request_duration_seconds_bucket" in body


def test_db_backed_job_metrics_present(client):
    body = client.get("/metrics").text
    for st in ("queued", "processing", "done", "failed"):
        assert f'spendwise_uploads{{status="{st}"}}' in body
    client.post("/auth/login", json={"email": "viewer@acme.demo", "password": config.DEMO_USER_PASSWORD})
    assert 'spendwise_login_attempts_total{result="success"}' in client.get("/metrics").text


def test_metrics_protected_by_token_and_disabled_in_production(client, monkeypatch):
    monkeypatch.setattr(config, "METRICS_TOKEN", "s3cret-metrics-token")
    assert client.get("/metrics").status_code == 401
    assert client.get("/metrics", headers={"Authorization": "Bearer wrong"}).status_code == 401
    assert client.get("/metrics", headers={"Authorization": "Bearer s3cret-metrics-token"}).status_code == 200
    monkeypatch.setattr(config, "METRICS_TOKEN", "")
    monkeypatch.setattr(config, "APP_ENV", "production")
    assert client.get("/metrics").status_code == 404


def test_health_live_and_ready(client):
    assert client.get("/health/live").json() == {"status": "alive"}
    r = client.get("/health/ready")
    assert r.status_code == 200 and r.json()["checks"] == {"database": True, "cache": True}


def test_unhandled_error_returns_clean_500_with_request_id(client):
    def boom():
        return 1 / 0
    app.add_api_route("/__boom", boom)
    try:
        r = client.get("/__boom", headers={"X-Request-ID": "boom-1"})
    finally:
        app.router.routes = [x for x in app.router.routes if getattr(x, "path", "") != "/__boom"]
    assert r.status_code == 500
    assert r.json() == {"detail": "Internal server error", "request_id": "boom-1"}        # no stack trace leaked


def test_json_formatter_outputs_parseable_json_with_fields():
    rec = logging.LogRecord("spendwise.api", logging.INFO, __file__, 1, "request", (), None)
    rec.fields = {"request_id": "r1", "status": 200}
    out = json.loads(JsonFormatter().format(rec))
    assert out["msg"] == "request" and out["request_id"] == "r1" and out["status"] == 200 and out["level"] == "INFO"


def test_logs_never_contain_passwords_or_tokens(client, caplog):
    caplog.set_level(logging.INFO)
    secret = "Sup3r-S3cret-P4ssw0rd!"
    r = client.post("/auth/login", json={"email": "admin@acme.demo", "password": secret})
    assert r.status_code == 401
    client.post("/auth/login", json={"email": "admin@acme.demo", "password": config.DEMO_USER_PASSWORD})
    token = client.post("/auth/login", json={"email": "viewer@acme.demo",
                                             "password": config.DEMO_USER_PASSWORD}).json()["access_token"]
    client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    client.get("/analytics/overview", headers=H)
    assert secret not in caplog.text and token not in caplog.text and "demo-acme-key" not in caplog.text
    assert any(getattr(rec, "fields", {}).get("route") == "/auth/login" for rec in caplog.records)
