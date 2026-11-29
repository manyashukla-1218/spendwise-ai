"""Turn Locust's CSV output into a markdown table you can paste into docs/performance.md.
    python scripts/summarize_loadtest.py loadtest/results/run_stats.csv"""
import csv
import sys

rows = list(csv.DictReader(open(sys.argv[1], newline="")))
print("| Endpoint | Requests | Failures | Median (ms) | p95 (ms) | p99 (ms) | Req/s |")
print("|---|---:|---:|---:|---:|---:|---:|")
for r in sorted(rows, key=lambda x: (x["Name"] == "Aggregated", -float(x["95%"] or 0))):
    name = "**TOTAL**" if r["Name"] == "Aggregated" else r["Name"]
    print(f"| {name} | {r['Request Count']} | {r['Failure Count']} | {float(r['Median Response Time']):.0f} | "
          f"{float(r['95%']):.0f} | {float(r['99%']):.0f} | {float(r['Requests/s']):.1f} |")
