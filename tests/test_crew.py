"""CrewAI version of the agent, with a scripted model. Skipped when CrewAI is not installed."""
import json
import socket

import pytest

pytest.importorskip("crewai")

from ops_agent.agent import Agent
from ops_agent.crew_agent import CrewAgent
from ops_agent.tools import SPECS
from tests.test_agent import GOOD, LOGS, SC, SEARCH, Scripted

SUBMIT = ("submit_diagnosis", GOOD)


class Recorder(Scripted):
    """Also records the tool definitions and every prompt."""

    def __init__(self, *calls):
        super().__init__(*calls)
        self.tools, self.prompts = [], []

    def chat(self, messages, tools=None, **kw):
        self.tools.append(tools)
        self.prompts.append(json.loads(json.dumps(messages)))
        return super().chat(messages, tools, **kw)


def run(index, store, *calls, **kw):
    llm = Recorder(*calls)
    return CrewAgent(llm, index, store, **kw).run(SC, "i1"), llm


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    """Any connection to another machine (telemetry, tracing, hosted model) fails the test."""
    tried, real = [], socket.socket.connect

    def connect(self, address):
        if isinstance(address, tuple) and address[0] not in ("127.0.0.1", "::1"):
            tried.append(address)
            raise OSError("network is closed in tests")
        return real(self, address)
    monkeypatch.setattr(socket.socket, "connect", connect)
    monkeypatch.setattr(socket, "getaddrinfo", lambda host, *a, **k: tried.append(host) or [])
    yield
    assert tried == []


def test_same_calls_give_the_same_result_as_langgraph(index, store):
    crew, llm = run(index, store, LOGS, SEARCH, SUBMIT)
    graph = Agent(Scripted(LOGS, SEARCH, SUBMIT), index, store).run(SC, "i1")
    assert crew["status"] == "awaiting_approval" and store.get(crew["action_id"])["status"] == "pending"
    same = ("status", "fault", "action", "runbook", "evidence", "problems", "retrieved")
    assert {k: crew[k] for k in same} == {k: graph[k] for k in same}
    assert [s["name"] for s in crew["trace"] if s["type"] == "tool"] == [LOGS[0], SEARCH[0], SUBMIT[0]]
    assert crew["usage"]["llm_calls"] == 3 and llm.tools == [SPECS] * 3


@pytest.mark.parametrize("change", [{"action": "wipe_disk"}, {"fault": "memory_leak"}, {"runbook": "RB-99"},
                                    {"evidence": "'fan tray removed by hand'"}])
def test_unsupported_answer_goes_to_human(index, store, change):
    r, _ = run(index, store, LOGS, SEARCH, ("submit_diagnosis", GOOD | change))
    assert r["status"] == "needs_human_review" and r["action_id"] is None and r["problems"]


def test_tool_results_reach_the_model(index, store):
    _, llm = run(index, store, LOGS, SEARCH, SUBMIT)
    assert "No space left on device" in json.dumps(llm.prompts[1])
    assert "disk_full" not in json.dumps(llm.prompts[0])


def test_loop_is_bounded(index, store):
    r, _ = run(index, store, *[LOGS] * 50, max_steps=4)
    assert r["status"] == "needs_human_review" and r["usage"]["llm_calls"] == 4


def test_text_without_tool_call_is_sent_back(index, store):
    r, _ = run(index, store, None, LOGS, SEARCH, SUBMIT)
    assert r["status"] == "awaiting_approval" and r["usage"]["llm_calls"] == 4


def test_bad_tool_calls_do_not_crash(index, store):
    r, _ = run(index, store, ("rm_rf", {}), ("get_metrics", {"host": "r9-n99"}), LOGS, SEARCH, SUBMIT)
    assert r["status"] == "awaiting_approval"
    assert sum("error:" in s.get("result", "") for s in r["trace"]) == 2


def test_model_error_is_not_hidden(index, store):
    class Broken:
        def chat(self, *a, **k):
            raise ConnectionError("model server down")
    with pytest.raises(Exception, match="model server down"):
        CrewAgent(Broken(), index, store).run(SC)
