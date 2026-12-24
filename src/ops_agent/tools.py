"""Read-only tools given to the model, plus the final `submit_diagnosis` tool."""
from __future__ import annotations

from .guard import ACTIONS
from .rag import RunbookIndex
from .scenarios import FAULTS, NORMAL, Scenario


def _fn(name: str, desc: str, props: dict) -> dict:
    return {"type": "function", "function": {"name": name, "description": desc, "parameters": {
        "type": "object", "properties": props, "required": list(props), "additionalProperties": False}}}


_S = {"type": "string"}
DIAGNOSIS = {"fault": {"type": "string", "enum": list(FAULTS)},
             "action": {"type": "string", "enum": sorted(ACTIONS)},
             "runbook": {"type": "string", "description": "Runbook id that supports the answer, e.g. RB-03"},
             "evidence": {"type": "string", "description": "The measured values or log line that prove it"}}
SPECS = [
    _fn("get_metrics", "Current value, value one hour ago and normal value of each metric of a host", {"host": _S}),
    _fn("get_logs", "Recent log lines of a host", {"host": _S}),
    _fn("compare_rack", "Temperature and fan speed of the other hosts of the same rack", {"host": _S}),
    _fn("search_runbooks", "Search runbooks from a description of the symptoms", {"query": _S}),
    _fn("submit_diagnosis", "Give the final answer. Call it once, after reading metrics, logs and runbooks",
        DIAGNOSIS),
]


def level(metric: str, value: float) -> str:
    """Label a value HIGH, LOW or normal in code: small models misread raw numbers."""
    normal = NORMAL[metric][0]
    tolerance = 0.5 if metric == "psu_ok_count" else max(0.25 * normal, 1.0)
    return "normal" if abs(value - normal) <= tolerance else ("HIGH" if value > normal else "LOW")


class Toolbox:
    """Tools bound to one incident. The model can only read hosts that belong to it."""

    def __init__(self, sc: Scenario, index: RunbookIndex):
        self.sc, self.index, self.retrieved = sc, index, []
        self.observed = ""  # telemetry and logs read so far, without runbook text

    def call(self, name: str, args: dict) -> str:
        fn = getattr(self, f"_{name}", None) if name in {s["function"]["name"] for s in SPECS[:-1]} else None
        if fn is None:
            return f"error: unknown tool {name}"
        try:
            result = fn(**args)
            if name != "search_runbooks":
                self.observed += result + "\n"
            return result
        except TypeError:
            return f"error: wrong arguments for {name}"
        except KeyError:
            return f"error: unknown host. Hosts of this incident: {', '.join(self.sc.metrics)}"

    def _get_metrics(self, host: str) -> str:
        return "metric: now LEVEL (1 h ago, usual)\n" + "\n".join(
            f"{m}: {v[-1]:g} {level(m, v[-1])} ({v[0]:g}, {NORMAL[m][0]:g})" for m, v in self.sc.metrics[host].items())

    def _get_logs(self, host: str) -> str:
        return "<untrusted_logs>\n" + "\n".join(self.sc.logs[host]) + "\n</untrusted_logs>"

    def _compare_rack(self, host: str) -> str:
        self.sc.metrics[host]
        return "\n".join(f"{h}: " + ", ".join(f"{m}={self.sc.metrics[h][m][-1]:g} {level(m, self.sc.metrics[h][m][-1])}" for m in
                         ("inlet_temp_c", "cpu_temp_c", "fan_rpm")) for h in self.sc.metrics if h != host)

    def _search_runbooks(self, query: str) -> str:
        hits = self.index.search(str(query))
        self.retrieved += [r for r, _ in hits]
        return "\n---\n".join(self.index.full[r] for r, _ in hits)
