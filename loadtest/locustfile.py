"""Realistic read-heavy traffic for SpendWise AI (analysts browsing dashboards).

Run the API with a high rate limit, otherwise the per-tenant limiter (120 req/min) will answer 429:
    $env:RATE_LIMIT_PER_MIN="1000000"; python -m uvicorn backend.app.main:app --port 8000
Seed data once (python loadtest/seed.py), then:
    locust -f loadtest/locustfile.py --headless -u 50 -r 10 -t 60s --host http://localhost:8000 --csv loadtest/results/run
Optional: LOAD_INCLUDE_COPILOT=1 adds copilot calls (they hit your LLM provider if LLM_API_KEY is set, so off by default).
"""
import os
import random

from locust import HttpUser, between, task

API_KEY = os.getenv("LOAD_API_KEY", "demo-acme-key")
INCLUDE_COPILOT = os.getenv("LOAD_INCLUDE_COPILOT") == "1"


class Analyst(HttpUser):
    wait_time = between(0.2, 1.0)

    def on_start(self):
        self.client.headers.update({"X-API-Key": API_KEY})

    # ---- cached analytics (the common path) ----
    @task(10)
    def overview(self):
        self.client.get("/analytics/overview", name="GET /analytics/overview")

    @task(6)
    def categories(self):
        self.client.get("/analytics/categories", name="GET /analytics/categories")

    @task(4)
    def suppliers(self):
        self.client.get("/analytics/suppliers?n=10", name="GET /analytics/suppliers")

    @task(3)
    def price_variance(self):
        self.client.get("/analytics/price-variance", name="GET /analytics/price-variance")

    @task(2)
    def tail_spend(self):
        self.client.get("/analytics/tail-spend", name="GET /analytics/tail-spend")

    @task(2)
    def trend(self):
        self.client.get("/analytics/trend", name="GET /analytics/trend")

    # ---- heavier / paginated reads ----
    @task(3)
    def anomalies(self):
        self.client.get("/analytics/anomalies?limit=50", name="GET /analytics/anomalies")

    @task(3)
    def transactions(self):
        self.client.get(f"/analytics/transactions?limit=50&offset={random.randrange(0, 9000, 50)}",
                        name="GET /analytics/transactions")

    @task(3)
    def review_queue(self):
        self.client.get("/review/classifications?limit=10", name="GET /review/classifications")

    @task(2)
    def uploads(self):
        self.client.get("/uploads", name="GET /uploads")

    @task(1)
    def ready(self):
        self.client.get("/health/ready", name="GET /health/ready")

    @task(1)
    def copilot(self):
        if INCLUDE_COPILOT:
            self.client.post("/copilot", json={"question": "which items have the biggest price variance?"},
                             name="POST /copilot")
