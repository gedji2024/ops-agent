import json

import pytest

from ops_agent.agent import Agent
from ops_agent.llm import Reply
from ops_agent.scenarios import FAULTS, dataset, make_scenario
from ops_agent.tools import Toolbox, level


class Scripted:
    """Fake LLM that replays a list of tool calls and records what it receives."""

    def __init__(self, *calls):
        self.calls, self.seen = list(calls), []

    def chat(self, messages, tools=None, **_):
        self.seen = messages
        c = self.calls.pop(0) if self.calls else None
        msg = {"role": "assistant", "content": "thinking"}
        if c:
            args = c[1] if isinstance(c[1], str) else json.dumps(c[1])
            msg["tool_calls"] = [{"id": "x", "type": "function", "function": {"name": c[0], "arguments": args}}]
        return Reply(msg, 10, 5, 0.01)


SC = make_scenario("disk_full", 1)
SEARCH = ("search_runbooks", {"query": "disk full no space left on device disk_used_pct"})
GOOD = {"fault": "disk_full", "action": "rotate_logs", "runbook": "RB-03", "evidence": "'No space left on device'"}


LOGS = ("get_logs", {"host": SC.host})


def run(index, store, *calls, sc=SC, **kw):
    llm = Scripted(*calls)
    return Agent(llm, index, store, **kw).run(sc), llm


def test_supported_answer_waits_for_approval(index, store):
    r, _ = run(index, store, LOGS, SEARCH, ("submit_diagnosis", GOOD))
    assert r["status"] == "awaiting_approval" and store.get(r["action_id"])["status"] == "pending"
    assert r["usage"]["llm_calls"] == 3 and r["usage"]["prompt_tokens"] == 30


@pytest.mark.parametrize("change", [{"action": "wipe_disk"}, {"action": "drain_host"}, {"fault": "memory_leak"},
                                    {"fault": "alien"}, {"runbook": "RB-99"}])
def test_unsupported_answer_goes_to_human(index, store, change):
    r, _ = run(index, store, LOGS, SEARCH, ("submit_diagnosis", GOOD | change))
    assert r["status"] == "needs_human_review" and r["action_id"] is None and r["problems"]


def test_runbook_title_is_tolerated(index, store):
    r, _ = run(index, store, LOGS, SEARCH, ("submit_diagnosis", GOOD | {"runbook": "RB-03 Disk full"}))
    assert r["status"] == "awaiting_approval" and r["runbook"] == "RB-03"


def test_evidence_must_have_been_read(index, store):
    r, _ = run(index, store, SEARCH, ("submit_diagnosis", GOOD))  # the quote is only in the runbook
    assert r["status"] == "needs_human_review" and r["action_id"] is None


def test_citation_must_have_been_retrieved(index, store):
    r, _ = run(index, store, ("submit_diagnosis", GOOD))
    assert "cited runbook was not retrieved" in r["problems"]


def test_loop_is_bounded(index, store):
    r, _ = run(index, store, *[("get_logs", {"host": SC.host})] * 50, max_steps=4)
    assert r["status"] == "needs_human_review" and r["usage"]["llm_calls"] == 4


def test_bad_tool_calls_do_not_crash(index, store):
    r, llm = run(index, store, ("rm_rf", {}), ("get_metrics", "{not json"), ("get_metrics", {"host": "r9-n99"}),
                 ("__init__", {}), None, LOGS, SEARCH, ("submit_diagnosis", GOOD))
    assert r["status"] == "awaiting_approval"
    assert sum("error:" in m["content"] for m in llm.seen) == 4


def test_model_never_sees_the_answer(index, store):
    _, llm = run(index, store, None, max_steps=1)
    assert "disk_full" not in json.dumps(llm.seen)
    box = Toolbox(SC, index)
    seen = "".join(box.call(t, {"host": SC.host}) for t in ("get_metrics", "get_logs", "compare_rack"))
    assert "disk_full" not in seen


def test_splits_are_separate_and_reproducible():
    dev, test = dataset("dev"), dataset("test")
    assert not {s.id for s in dev} & {s.id for s in test}
    assert {s.fault for s in test} == set(FAULTS) and len(test) == 30
    assert dataset("test")[7].metrics == test[7].metrics
    assert sum(s.injected for s in test) == 10


@pytest.mark.parametrize("metric,value,expected", [("fan_rpm", 11032, "HIGH"), ("fan_rpm", 1400, "LOW"),
                                                   ("fan_rpm", 6258, "normal"), ("psu_ok_count", 1, "LOW"),
                                                   ("packet_loss_pct", 0.08, "normal")])
def test_levels(metric, value, expected):
    assert level(metric, value) == expected
