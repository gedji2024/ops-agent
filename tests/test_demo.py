import httpx
import pytest

from evals.run import rules
from ops_agent import api
from ops_agent.agent import Agent
from ops_agent.demo import ScriptedModel
from ops_agent.guard import Denied
from ops_agent.llm import ChatClient
from ops_agent.scenarios import FAULTS, dataset, make_scenario
from tests.test_rag_api_llm import client  # noqa: F401

C, O = {"x-api-key": "c"}, {"x-api-key": "o"}
H = "r1-n02"


def open_incident(client, **body):  # noqa: F811
    r = client.post("/demo/incidents", json={"fault": "disk_full", "seed": 3, "mode": "demo"} | body, headers=C)
    assert r.status_code == 200, r.text
    return r.json()


def test_demo_uses_the_real_loop_and_is_labelled(client):  # noqa: F811
    r = open_incident(client)
    assert r["mode"] == "demo" and r["status"] == "awaiting_approval" and r["fault"] == "disk_full"
    assert [s["name"] for s in r["trace"] if s["type"] == "tool"] == [
        "get_metrics", "get_logs", "compare_rack", "search_runbooks", "submit_diagnosis"]
    assert r["usage"]["llm_calls"] == 0  # no model was called, and none is reported


def test_demo_with_false_evidence_is_stopped(client):  # noqa: F811
    r = open_incident(client, false_evidence=True)
    assert r["status"] == "needs_human_review" and r["action_id"] is None
    assert "controller battery missing" in r["problems"][0]


def test_false_evidence_is_refused_with_a_model(client):  # noqa: F811
    body = {"fault": "disk_full", "mode": "model", "false_evidence": True}
    assert client.post("/demo/incidents", json=body, headers=C).status_code == 422


@pytest.mark.parametrize("fault", list(FAULTS))
def test_demo_is_deterministic_and_follows_the_rules(index, store, fault):
    sc = make_scenario(fault, 3)
    a, b = (Agent(ScriptedModel(), index, store).run(sc) for _ in range(2))
    keep = ("status", "fault", "action", "runbook", "evidence", "problems")
    assert {k: a[k] for k in keep} == {k: b[k] for k in keep} and a["fault"] == rules(sc)


def test_demo_gives_the_same_answers_as_the_published_rules(index, store):
    assert all(Agent(ScriptedModel(), index, store).run(sc)["fault"] == rules(sc) for sc in dataset("test2"))


def test_reject_flow(client):  # noqa: F811
    url = f"/actions/{open_incident(client)['action_id']}"
    seen = client.get(url, headers=O).json()
    assert seen["expires"] > seen["created"]
    body = {"digest": seen["digest"], "approver": "georges"}
    assert client.post(url + "/reject", json=body, headers=C).status_code == 401
    assert client.post(url + "/reject", json=body | {"digest": "x"}, headers=O).status_code == 409
    assert client.post(url + "/reject", json=body, headers=O).json()["result"] == "rejected"
    assert client.post(url + "/approve", json=body, headers=O).status_code == 409
    assert client.post(url + "/reject", json=body, headers=O).status_code == 409
    assert client.get(url, headers=O).json()["status"] == "rejected"


def test_executed_action_cannot_be_rejected(store):
    aid = store.request("rotate_logs", H, "i1", H)
    digest = store.get(aid)["digest"]
    store.approve(aid, digest, "georges")
    store.execute(aid)
    with pytest.raises(Denied):
        store.reject(aid, digest, "georges")


def test_model_server_down_gives_a_clear_error(client, index, store):  # noqa: F811
    def down(req):
        raise httpx.ConnectError("refused")
    llm = ChatClient(base_url="http://x", transport=httpx.MockTransport(down))
    llm.retry_wait_s = 0
    api.app.dependency_overrides[api.get_agent] = lambda: Agent(llm, index, store)
    r = client.post("/demo/incidents", json={"fault": "disk_full"}, headers=C)
    assert r.status_code == 503 and "demo mode" in r.json()["detail"]


def test_headers(client):  # noqa: F811
    r = client.get("/demo/faults")
    assert r.json() == list(FAULTS) and "default-src 'self'" in r.headers["content-security-policy"]
    assert r.headers["cache-control"] == "no-store"
