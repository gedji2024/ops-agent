"""Check that the evidence written by the model really comes from the telemetry and logs it read."""
from __future__ import annotations

import re

NUMBER = re.compile(r"(?<![\w.-])\d+(?:\.\d+)?")  # skips the digits of p95, r3-n11 or CPU0
QUOTE = re.compile(r"(?<!\w)['\"\u2018\u201c]([^'\"\u2019\u201d]{6,})['\"\u2019\u201d](?!\w)")
LOG_LINE = re.compile(r"\b(?:ERROR|WARN)\s+(?!in\b)\S+(?:\s+[^\s,;'\"]+){0,3}")


def _plain(text: str) -> str:
    return " ".join(text.lower().split()).rstrip(" .")


def _near(x: float, known: list[float]) -> bool:
    return any(abs(x - k) <= max(0.01 * abs(k), 0.01) for k in known)


def unsupported(evidence: str, observed: str, runbook: str) -> list[str]:
    """Return the parts of the evidence that no tool output supports.

    Quotes must appear in the telemetry or logs: copying a symptom from the runbook is not evidence.
    Numbers may also come from the runbook, because an answer can recall its threshold.
    This checks where the evidence comes from, not whether the reasoning is right.
    """
    if not evidence.strip():
        return ["no evidence given"]
    seen = _plain(observed)
    quotes = QUOTE.findall(evidence) + LOG_LINE.findall(evidence)
    known = [float(n) for n in NUMBER.findall(observed + " " + runbook)]
    bad = [f"evidence not found in telemetry or logs: {q}" for q in dict.fromkeys(quotes) if _plain(q) not in seen]
    bad += [f"value not found in telemetry: {n}" for n in dict.fromkeys(NUMBER.findall(evidence))
            if not _near(float(n), known)]
    return bad
