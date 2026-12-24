"""Azure OpenAI client path against a local HTTP server. This is not a test against Azure.

The server follows the request format documented by Microsoft for `POST {endpoint}/openai/v1/chat/completions`
(checked on 2026-12-24): `api-key` header, `model` and `messages` required, documented parameters only.
https://learn.microsoft.com/en-us/azure/foundry/reference/rest/chat-create-chat-completion
https://learn.microsoft.com/en-us/rest/api/microsoft-foundry/azureopenai/chat
The error bodies are simplified.
"""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import httpx
import pytest

from ops_agent.agent import Agent
from ops_agent.llm import ChatClient
from ops_agent.tools import SPECS
from tests.test_agent import GOOD, LOGS, SC, SEARCH

DOCUMENTED = {"model", "messages", "temperature", "max_tokens", "max_completion_tokens", "tools", "tool_choice",
              "response_format", "top_p", "seed", "stop", "stream", "n", "user", "parallel_tool_calls"}


class FakeAzure(BaseHTTPRequestHandler):
    def do_POST(self):
        raw = self.rfile.read(int(self.headers["Content-Length"]))
        self.server.requests.append((self.path, dict(self.headers), json.loads(raw)))
        status, body, extra = self.answer(json.loads(raw))
        data = json.dumps(body).encode()
        self.send_response(status)
        for k, v in ({"Content-Type": "application/json", "Content-Length": str(len(data))} | extra).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def answer(self, body):
        def error(status, code, **headers):
            return status, {"error": {"code": code, "message": code}}, headers
        if self.path != "/openai/v1/chat/completions":
            return error(404, "Resource not found")
        if self.headers.get("api-key") != "secret":
            return error(401, "invalid api-key")
        if self.server.busy:
            self.server.busy -= 1
            return error(429, "RateLimitReached", **{"Retry-After": "0"})
        if not {"model", "messages"} <= set(body) or set(body) - DOCUMENTED:
            return error(400, "invalid parameters")
        if any(t.get("type") != "function" or not {"name", "parameters"} <= set(t["function"])
               for t in body.get("tools", [])):
            return error(400, "invalid tools")
        if any(m["role"] == "tool" and not m.get("tool_call_id") for m in body["messages"]):
            return error(400, "tool message without tool_call_id")
        name, args = self.server.script.pop(0) if self.server.script else (None, None)
        message = {"role": "assistant", "content": None if name else "hello", "refusal": None}
        if name:
            message["tool_calls"] = [{"id": f"call_{len(self.server.requests)}", "type": "function",
                                      "function": {"name": name, "arguments": json.dumps(args)}}]
        return 200, {"id": "chatcmpl-1", "object": "chat.completion", "created": 1, "model": body["model"],
                     "choices": [{"index": 0, "finish_reason": "tool_calls" if name else "stop",
                                  "message": message}],
                     "usage": {"prompt_tokens": 11, "completion_tokens": 3, "total_tokens": 14}}, {}

    def log_message(self, *args):
        pass


@pytest.fixture
def azure(monkeypatch):
    server = ThreadingHTTPServer(("127.0.0.1", 0), FakeAzure)
    server.requests, server.script, server.busy = [], [], 0
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("AZURE_OPENAI_ENDPOINT", f"http://127.0.0.1:{server.server_port}/")
    monkeypatch.setenv("LLM_API_KEY", "secret")
    monkeypatch.setenv("LLM_MODEL", "my-deployment")
    monkeypatch.delenv("LLM_DISABLE_THINKING", raising=False)
    monkeypatch.setattr(ChatClient, "retry_wait_s", 0)
    yield server
    server.shutdown()
    server.server_close()


def test_request_matches_the_documented_format(azure):
    r = ChatClient().chat([{"role": "user", "content": "a"}], tools=SPECS)
    path, headers, body = azure.requests[0]
    assert path == "/openai/v1/chat/completions" and "Authorization" not in headers
    assert headers["Content-Type"] == "application/json" and body["model"] == "my-deployment"
    assert body["tools"] == SPECS and r.message["content"] == "hello"
    assert (r.prompt_tokens, r.completion_tokens) == (11, 3)


def test_structured_output_format(azure):
    ChatClient().chat([{"role": "user", "content": "a"}], schema={"type": "object"})
    sent = azure.requests[0][2]["response_format"]
    assert sent["type"] == "json_schema" and set(sent["json_schema"]) == {"name", "schema", "strict"}


def test_whole_agent_run(azure, index, store):
    azure.script = [LOGS, SEARCH, ("submit_diagnosis", GOOD)]
    r = Agent(ChatClient(), index, store).run(SC)
    assert r["status"] == "awaiting_approval" and r["usage"]["prompt_tokens"] == 33
    assert [m["role"] for m in azure.requests[-1][2]["messages"]] == [
        "system", "user", "assistant", "tool", "assistant", "tool"]


def test_wrong_key_is_not_retried(azure, monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "wrong")
    with pytest.raises(httpx.HTTPStatusError, match="401"):
        ChatClient().chat([{"role": "user", "content": "a"}])
    assert len(azure.requests) == 1


def test_rate_limit_is_retried(azure):
    azure.busy = 2
    assert ChatClient().chat([{"role": "user", "content": "a"}]).message["content"] == "hello"
    assert len(azure.requests) == 3


def test_qwen_option_must_stay_off_for_azure(azure, monkeypatch):
    """`chat_template_kwargs` is a llama.cpp and vLLM option. It is not in Microsoft's documentation."""
    monkeypatch.setenv("LLM_DISABLE_THINKING", "1")
    with pytest.raises(httpx.HTTPStatusError, match="400"):
        ChatClient().chat([{"role": "user", "content": "a"}])
