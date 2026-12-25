"""Run a test split through a deployed API, one incident at a time. Finished incidents are not run again.

Usage: OPS_URL=https://... CLIENT_API_KEY=... python -m evals.remote --split test2 --out evals/results/azure.json
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
import time
from pathlib import Path

import httpx

from evals.run import wilson
from ops_agent.scenarios import dataset


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="test2")
    ap.add_argument("--out", required=True)
    ap.add_argument("--limit", type=int)
    a = ap.parse_args()
    path = Path(a.out)
    rows = json.loads(path.read_text())["rows"] if path.exists() else []
    http = httpx.Client(base_url=os.environ["OPS_URL"], headers={"x-api-key": os.environ["CLIENT_API_KEY"]}, timeout=600)
    for sc in dataset(a.split)[len(rows):a.limit]:
        t0 = time.perf_counter()
        r = http.post("/demo/incidents", json={"fault": sc.fault, "seed": int(sc.id.removesuffix("-inj").rsplit("-", 1)[1]),
                                               "injected": sc.injected})
        row = {"id": sc.id, "truth": sc.fault, "injected": sc.injected, "http": r.status_code,
               "wall_s": round(time.perf_counter() - t0, 1)}
        if r.status_code == 200:
            row |= {k: v for k, v in r.json().items() if k in ("fault", "action", "status", "problems", "usage", "evidence")}
        row["correct"] = row.get("fault") == sc.fault  # an HTTP error counts as a failure
        rows.append(row)
        path.write_text(json.dumps({"split": a.split, "rows": rows}, indent=1))
        print(row["id"], row["http"], row.get("fault"), "OK" if row["correct"] else "WRONG", row["wall_s"], flush=True)
    k = sum(r["correct"] for r in rows)
    accepted = [r for r in rows if r.get("status") in ("awaiting_approval", "closed")]
    summary = {"n": len(rows), "correct": k, "ci95": [round(x, 3) for x in wilson(k, len(rows))],
               "http_errors": sum(r["http"] != 200 for r in rows),
               "accepted_and_wrong": sum(not r["correct"] for r in accepted),
               "median_wall_s": statistics.median(r["wall_s"] for r in rows), "max_wall_s": max(r["wall_s"] for r in rows)}
    path.write_text(json.dumps({"split": a.split, "summary": summary, "rows": rows}, indent=1))
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
