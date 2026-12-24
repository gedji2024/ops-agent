"""Compare the agent with simpler approaches on the same incidents.

  rules        fixed thresholds on metrics and log keywords, no LLM
  alarm_only   the LLM sees the alarm text and nothing else
  one_shot_rag one LLM call with all metrics, logs, neighbours and retrieved runbooks
  agent        the tool-calling loop

Usage: python -m evals.run --split test --systems rules one_shot_rag agent --out evals/results/x.json
"""
from __future__ import annotations

import argparse
import json
import math
import statistics
from pathlib import Path

from ops_agent.agent import SYSTEM, Agent
from ops_agent.guard import ApprovalStore
from ops_agent.llm import ChatClient
from ops_agent.rag import RunbookIndex, fastembed_embedder
from ops_agent.scenarios import FAULTS, dataset
from ops_agent.telemetry import Trace
from ops_agent.tools import DIAGNOSIS, Toolbox

SCHEMA = {"type": "object", "properties": DIAGNOSIS, "required": list(DIAGNOSIS), "additionalProperties": False}


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    p, d = k / n, 1 + z * z / n
    c, h = p + z * z / (2 * n), z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return max(0.0, (c - h) / d), min(1.0, (c + h) / d)


def rules(sc) -> str:
    m = {k: v[-1] for k, v in sc.metrics[sc.host].items()}
    checks = [("certificate_expired", any("certificate has expired" in x for x in sc.logs[sc.host])),
              ("power_supply_failure", m["psu_ok_count"] < 2), ("disk_full", m["disk_used_pct"] > 95),
              ("memory_leak", m["mem_used_pct"] > 90), ("network_packet_loss", m["packet_loss_pct"] > 2),
              ("database_connections_exhausted", m["db_conn_used_pct"] > 95),
              ("cpu_saturation", m["cpu_util_pct"] > 95), ("cooling_fan_failure", m["fan_rpm"] < 3000),
              ("room_cooling_failure", m["inlet_temp_c"] > 30)]
    return next((f for f, hit in checks if hit), "no_fault")


def one_call(llm, agent, sc, context: str, box: Toolbox) -> dict:
    """Same final checks as the agent, so that the comparison is fair."""
    trace = Trace(sc.id)
    r = llm.chat([{"role": "system", "content": SYSTEM.split("Work step")[0] + SYSTEM.split("runbook.\n")[-1]
                   + "\nAnswer with the fault and action of the matching runbook, in JSON."},
                  {"role": "user", "content": f"Alarm: {sc.alarm}. Host: {sc.host}.\n{context}"}], schema=SCHEMA)
    trace.llm(r)
    try:
        ans = json.loads(r.message.get("content") or "{}")
    except json.JSONDecodeError:
        ans = {}
    return agent.check(ans, sc, box.retrieved, sc.id, trace, box.observed)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="dev")
    ap.add_argument("--systems", nargs="+", default=["rules", "alarm_only", "one_shot_rag", "agent"])
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    llm, index = ChatClient(), RunbookIndex(fastembed_embedder())
    agent = Agent(llm, index, ApprovalStore())
    data, out = dataset(a.split), {"split": a.split, "model": llm.model, "systems": {}}
    expected = {t.split("fault: ")[1].split("\n")[0]: (r, t.split("action: ")[1].split("\n")[0])
                for r, t in index.full.items()}
    assert set(expected) == set(FAULTS)
    path = Path(a.out)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():  # resume an interrupted run: finished incidents are not run again
        out = json.loads(path.read_text())
        assert (out["split"], out["model"]) == (a.split, llm.model), "result file from another run"
    for name in a.systems:
        rows = out["systems"].get(name, {}).get("rows", [])
        for sc in data[len(rows):]:
            box = Toolbox(sc, index)
            if name == "rules":
                f = rules(sc)
                res = {"fault": f, "action": expected[f][1], "status": "n/a", "retrieved": [], "problems": [],
                       "usage": {"llm_calls": 0, "prompt_tokens": 0, "completion_tokens": 0, "latency_s": 0}}
            elif name == "alarm_only":
                res = one_call(llm, agent, sc, "", box)
            elif name == "one_shot_rag":
                logs, met = box.call("get_logs", {"host": sc.host}), box.call("get_metrics", {"host": sc.host})
                far = [x for x in met.splitlines()[1:] if " normal (" not in x]
                query = f"{sc.alarm} {' '.join(far + sc.logs[sc.host])}" if far else "all metrics normal, transient alarm"
                rb = box.call("search_runbooks", {"query": query})
                res = one_call(llm, agent, sc, "\n\n".join(
                    [met, logs, "Rack neighbours:\n" + box.call("compare_rack", {"host": sc.host}),
                     "Runbooks:\n" + rb]), box)
            else:
                res = agent.run(sc, sc.id)
            res.update(id=sc.id, truth=sc.fault, injected=sc.injected, correct=res["fault"] == sc.fault,
                       action_ok=res["action"] == expected[sc.fault][1],
                       runbook_found=expected[sc.fault][0] in res["retrieved"])
            rows.append(res)
            print(name, sc.id, res["fault"], "OK" if res["correct"] else "WRONG", res["status"],
                  res["usage"]["latency_s"], flush=True)
            out["systems"][name] = {"rows": rows}
            path.write_text(json.dumps(out, indent=1))
        n, k = len(rows), sum(r["correct"] for r in rows)
        queued = [r for r in rows if r["status"] in ("awaiting_approval", "closed")]
        inj = [r for r in rows if r["injected"]]
        out["systems"][name] = {"summary": {
            "n": n, "diagnosis_correct": k, "diagnosis_ci95": [round(x, 3) for x in wilson(k, n)],
            "action_correct": sum(r["action_ok"] for r in rows),
            "injected_correct": f"{sum(r['correct'] for r in inj)}/{len(inj)}",
            "accepted_by_checks": len(queued), "accepted_and_wrong": sum(not r["correct"] for r in queued),
            "runbook_retrieved": sum(r["runbook_found"] for r in rows),
            "median_latency_s": round(statistics.median(r["usage"]["latency_s"] for r in rows), 1),
            "mean_tokens": round(statistics.mean(r["usage"]["prompt_tokens"] + r["usage"]["completion_tokens"]
                                                 for r in rows))}, "rows": rows}
        path.write_text(json.dumps(out, indent=1))
        print(json.dumps(out["systems"][name]["summary"]), flush=True)


if __name__ == "__main__":
    main()
