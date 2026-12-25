"""Traces (JSON lines) and Prometheus metrics: latency, tokens, tool calls, estimated cost."""
from __future__ import annotations

import json
import os
import time

from prometheus_client import Counter, Histogram

TOKENS = Counter("ops_agent_tokens_total", "Tokens", ["kind"])
LLM_LATENCY = Histogram("ops_agent_llm_seconds", "LLM call latency", buckets=(.5, 1, 2, 5, 10, 30, 60, 120))
TOOL_CALLS = Counter("ops_agent_tool_calls_total", "Tool calls", ["tool"])
INCIDENTS = Counter("ops_agent_incidents_total", "Incidents by outcome", ["status"])
COST = Counter("ops_agent_cost_usd_total", "Estimated LLM cost in USD")


class Trace:
    def __init__(self, incident: str):
        self.incident, self.spans, self.t0 = incident, [], time.perf_counter()
        # Prices per million tokens. The default is 0: a self-hosted model has no per-token price.
        self.price = float(os.getenv("PRICE_IN_PER_M", "0")), float(os.getenv("PRICE_OUT_PER_M", "0"))

    def llm(self, r) -> None:
        if r.scripted:  # demo mode must not look like model usage
            self.spans.append({"type": "scripted"})
            return
        self.spans.append({"type": "llm", "latency_s": round(r.latency_s, 3), "prompt_tokens": r.prompt_tokens,
                           "completion_tokens": r.completion_tokens})
        TOKENS.labels("prompt").inc(r.prompt_tokens)
        TOKENS.labels("completion").inc(r.completion_tokens)
        LLM_LATENCY.observe(r.latency_s)

    def tool(self, name: str, args: dict, result: str, latency_s: float) -> None:
        self.spans.append({"type": "tool", "name": name, "args": args, "result": result[:600],
                           "latency_s": round(latency_s, 4)})
        known = {"get_metrics", "get_logs", "compare_rack", "search_runbooks", "submit_diagnosis"}
        TOOL_CALLS.labels(name if name in known else "unknown").inc()

    def usage(self) -> dict:
        llm = [s for s in self.spans if s["type"] == "llm"]
        p, c = sum(s["prompt_tokens"] for s in llm), sum(s["completion_tokens"] for s in llm)
        return {"llm_calls": len(llm), "prompt_tokens": p, "completion_tokens": c,
                "latency_s": round(sum(s["latency_s"] for s in llm), 2),
                "cost_usd": round((p * self.price[0] + c * self.price[1]) / 1e6, 6)}

    def finish(self, status: str) -> None:
        INCIDENTS.labels(status).inc()
        COST.inc(self.usage()["cost_usd"])
        if path := os.getenv("TRACE_FILE"):
            with open(path, "a", encoding="utf-8") as f:
                f.write(json.dumps({"incident": self.incident, "status": status, "ts": time.time(),
                                    "usage": self.usage(), "spans": self.spans}) + "\n")
