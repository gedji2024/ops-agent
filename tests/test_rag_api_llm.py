import json

import httpx
import pytest
from fastapi.testclient import TestClient

from ops_agent import api
from ops_agent.agent import Agent
from ops_agent.llm import ChatClient
from tests.test_agent import GOOD, LOGS, SEARCH, Scripted


def test_every_runbook_is_complete(index):
    assert len(index.full) == 10
    assert all({c.section for c in index.chunks if c.runbook == r} == {"Symptoms", "Diagnosis", "Response"}
               for r in index.full)


def test_search_finds_the_runbook(index):
    hits = index.search("certificate has expired TLS handshake")
    assert hits[0][0] == "RB-07" and len(hits) == 3


@pytest.fixture
def client(index, store, monkeypatch):
    monkeypatch.setenv("CLIENT_API_KEY", "c")
    monkeypatch.setenv("OPERATOR_API_KEY", "o")
    api.app.dependency_overrides = {
        api.get_store: lambda: store,
        api.get_agent: lambda: Agent(Scripted(LOGS, SEARCH, ("submit_diagnosis", GOOD)), index, store)}
    yield TestClient(api.app)
    api.app.dependency_overrides = {}


def test_full_http_flow(client):
    c, o = {"x-api-key": "c"}, {"x-api-key": "o"}
    r = client.post("/demo/incidents", json={"fault": "disk_full"}, headers=c).json()
    url = f"/actions/{r['action_id']}"
    assert client.get(url, headers=c).status_code == 401  # the client key cannot approve
    body = {"digest": client.get(url, headers=o).json()["digest"], "approver": "georges"}
    assert client.post(url + "/approve", json=body, headers=c).status_code == 401
    assert client.post(url + "/approve", json=body, headers=o).json()["result"] == "simulated"
    assert client.post(url + "/approve", json=body, headers=o).status_code == 409
    assert "ops_agent_tokens_total" in client.get("/metrics").text


def test_routes_are_closed_without_key(client, monkeypatch):
    assert client.post("/demo/incidents", json={"fault": "disk_full"}).status_code == 401
    monkeypatch.delenv("CLIENT_API_KEY")
    assert client.post("/demo/incidents", json={"fault": "disk_full"}, headers={"x-api-key": ""}).status_code == 401
    assert client.get("/healthz").status_code == 200


def test_unknown_fault_is_rejected(client):
    assert client.post("/demo/incidents", json={"fault": "x"}, headers={"x-api-key": "c"}).status_code == 422


@pytest.mark.parametrize("azure", [False, True])
def test_llm_request_format(monkeypatch, azure):
    seen = {}

    def handler(req):
        seen.update(url=str(req.url), headers=req.headers, body=json.loads(req.content))
        return httpx.Response(200, json={"choices": [{"message": {"content": "hi"}}],
                                         "usage": {"prompt_tokens": 7, "completion_tokens": 2}})
    monkeypatch.setenv("LLM_API_KEY", "k")
    if azure:
        monkeypatch.setenv("AZURE_OPENAI_ENDPOINT", "https://x.openai.azure.com/")
    r = ChatClient(model="m", transport=httpx.MockTransport(handler)).chat([{"role": "user", "content": "a"}])
    assert (r.prompt_tokens, r.completion_tokens) == (7, 2)
    if azure:
        assert seen["url"] == "https://x.openai.azure.com/openai/v1/chat/completions"
        assert seen["headers"]["api-key"] == "k"
    else:
        assert seen["headers"]["authorization"] == "Bearer k"


@pytest.mark.parametrize("failures,status,ok", [(2, 503, True), (3, 503, False), (1, 400, False), (2, None, True)])
def test_llm_retries(failures, status, ok):
    n = [0]

    def handler(req):
        n[0] += 1
        if n[0] <= failures:
            if status is None:
                raise httpx.ReadTimeout("slow")
            return httpx.Response(status)
        return httpx.Response(200, json={"choices": [{"message": {"content": "hi"}}]})
    c = ChatClient(model="m", base_url="http://x", transport=httpx.MockTransport(handler))
    c.retry_wait_s = 0
    if ok:
        assert c.chat([]).message["content"] == "hi"
    else:
        with pytest.raises(httpx.HTTPStatusError):
            c.chat([])
    assert n[0] == (1 if status == 400 else min(failures + 1, 3))
