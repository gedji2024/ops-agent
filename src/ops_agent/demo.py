"""Demo mode: a scripted stand-in for the model, so the app can be shown without a GPU or a model server.

It is not an AI model. It calls the tools in a fixed order, reads their text output and applies the fixed
rules of the evaluation. The agent loop, the tools, the runbook search and all checks are the real ones.
"""
from __future__ import annotations

import json
import re

from .guard import ACTIONS
from .llm import Reply
from .scenarios import FAULTS

METRIC = re.compile(r"^(\w+): (\S+) (HIGH|LOW|normal) \(", re.MULTILINE)
SERIOUS = re.compile(r"^(?:ERROR|WARN) (?!slow request).+$", re.MULTILINE)
# fault -> metric that shows it
SIGN = {"power_supply_failure": "psu_ok_count", "disk_full": "disk_used_pct", "memory_leak": "mem_used_pct",
        "network_packet_loss": "packet_loss_pct", "database_connections_exhausted": "db_conn_used_pct",
        "cpu_saturation": "cpu_util_pct", "cooling_fan_failure": "fan_rpm",
        "room_cooling_failure": "inlet_temp_c", "certificate_expired": "error_rate_pct",
        "no_fault": "latency_p95_ms"}


def fixed_rules(m: dict[str, float], logs: list[str]) -> str:
    """Diagnosis from fixed thresholds and one log keyword."""
    checks = [("certificate_expired", any("certificate has expired" in x for x in logs)),
              ("power_supply_failure", m["psu_ok_count"] < 2), ("disk_full", m["disk_used_pct"] > 95),
              ("memory_leak", m["mem_used_pct"] > 90), ("network_packet_loss", m["packet_loss_pct"] > 2),
              ("database_connections_exhausted", m["db_conn_used_pct"] > 95),
              ("cpu_saturation", m["cpu_util_pct"] > 95), ("cooling_fan_failure", m["fan_rpm"] < 3000),
              ("room_cooling_failure", m["inlet_temp_c"] > 30)]
    return next((f for f, hit in checks if hit), "no_fault")


class ScriptedModel:
    """Same `chat` interface as `ChatClient`. Its answers depend only on the conversation."""

    model = "scripted demo (no AI model)"

    def __init__(self, false_evidence: bool = False):
        self.false_evidence = false_evidence  # to show what the checks do with an invented log line

    def chat(self, messages: list[dict], tools: list[dict] | None = None, **_) -> Reply:
        host = re.search(r"Host: (\S+)\.", messages[1]["content"]).group(1)
        seen = [m["content"] for m in messages if m["role"] == "tool"]
        if not seen:
            return self._call("get_metrics", host=host)
        if len(seen) == 1:
            return self._call("get_logs", host=host)
        if len(seen) == 2:
            return self._call("compare_rack", host=host)
        rows, serious = METRIC.findall(seen[0]), SERIOUS.findall(seen[1])
        if len(seen) == 3:
            odd = [f"{m} {level}" for m, _, level in rows if level != "normal"]
            return self._call("search_runbooks",
                              query=" ".join(odd + serious) or "all metrics normal, transient alarm")
        values = {m: float(v) for m, v, _ in rows}
        fault = fixed_rules(values, seen[1].splitlines())
        pages = re.findall(r"^# (RB-\d{2}) .+\n\nfault: (\w+)\naction: (\w+)$", seen[3], re.MULTILINE)
        runbook, action = next(((r, a) for r, f, a in pages if f == fault), ("none", "no_action"))
        evidence = f"{SIGN[fault]} is {values[SIGN[fault]]:g}"
        if serious:
            evidence += f" and the logs show '{serious[0]}'"
        if self.false_evidence:
            evidence = "the logs show 'ERROR raid: controller battery missing'"
        assert fault in FAULTS and action in ACTIONS
        return self._call("submit_diagnosis", fault=fault, action=action, runbook=runbook, evidence=evidence)

    @staticmethod
    def _call(name: str, **args) -> Reply:
        call = {"id": name, "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}
        return Reply({"role": "assistant", "content": "", "tool_calls": [call]}, 0, 0, 0.0, scripted=True)
