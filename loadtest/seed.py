"""Upload the synthetic acme CSV through the API and wait until it is processed (so the load test has data).
    python loadtest/seed.py                      (API at http://localhost:8000, demo admin key)"""
import os
import sys
import time
from pathlib import Path

import requests

API = os.getenv("API_URL", "http://localhost:8000")
KEY = os.getenv("LOAD_API_KEY", "demo-acme-key")
CSV = Path(__file__).resolve().parents[1] / "data" / "generated" / "tenant_acme.csv"
H = {"X-API-Key": KEY}

r = requests.post(f"{API}/uploads", files={"file": (CSV.name, CSV.read_bytes(), "text/csv")}, headers=H, timeout=60)
r.raise_for_status()
body = r.json()
if body.get("duplicate"):
    print("Data already loaded (duplicate upload ignored).")
    sys.exit(0)
job = body["id"]
for _ in range(240):
    st = requests.get(f"{API}/uploads/{job}", headers=H, timeout=30).json()
    if st["status"] in ("done", "failed"):
        print(f"job {job}: {st['status']}, {st['rows_loaded']} rows in {st['duration_s']} s")
        sys.exit(0 if st["status"] == "done" else 1)
    time.sleep(1)
sys.exit("timed out waiting for the job")
