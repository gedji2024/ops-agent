import pytest

from ops_agent.evidence import unsupported

SEEN = """disk_used_pct: 60.49 normal (60.33, 61)
mem_used_pct: 98.9 HIGH (55.2, 55)
ERROR kernel: Out of memory: Killed process 4121 (api-worker)"""
RUNBOOK = "Confirm disk_used_pct above 95. Logs show 'No space left on device'."


@pytest.mark.parametrize("evidence", [
    "mem_used_pct is 98.9 and 'Out of memory' is in the logs", "mem_used_pct is at 99",
    "disk_used_pct is not above 95", "ERROR kernel: Out of memory: Killed process 4121 (api-worker)",
    "r3-n11's latency p95 is high on CPU0", "ERROR in logs: mem_used_pct 98.9"])
def test_supported(evidence):
    assert unsupported(evidence, SEEN, RUNBOOK) == []


@pytest.mark.parametrize("evidence", [
    "log: 'No space left on device'", "ERROR write failed: No space left", "mem_used_pct is 72.4", "", "  "])
def test_unsupported(evidence):
    assert unsupported(evidence, SEEN, RUNBOOK)
