"""Chat client for any OpenAI-compatible server (llama.cpp, vLLM, OpenAI) and for Azure OpenAI."""
from __future__ import annotations

import os
import time
from dataclasses import dataclass

import httpx


@dataclass
class Reply:
    message: dict
    prompt_tokens: int
    completion_tokens: int
    latency_s: float
    scripted: bool = False  # demo mode: no model was called


class ChatClient:
    retry_wait_s = 2.0

    def __init__(self, base_url: str | None = None, model: str | None = None, transport=None):
        self.model = model or os.getenv("LLM_MODEL", "local")
        endpoint, key = os.getenv("AZURE_OPENAI_ENDPOINT"), os.getenv("LLM_API_KEY", "")
        if endpoint and base_url is None:
            url, headers = f"{endpoint.rstrip('/')}/openai/v1", {"api-key": key}
        else:
            url = base_url or os.getenv("LLM_BASE_URL", "http://127.0.0.1:8080/v1")
            headers = {"Authorization": f"Bearer {key}"} if key else {}
        self.http = httpx.Client(base_url=url, headers=headers, timeout=float(os.getenv("LLM_TIMEOUT_S", "180")), transport=transport)

    def chat(self, messages: list[dict], tools: list[dict] | None = None, max_tokens: int = 350,
             schema: dict | None = None) -> Reply:
        body: dict = {"model": self.model, "messages": messages, "temperature": 0, "max_tokens": max_tokens}
        if os.getenv("LLM_DISABLE_THINKING") == "1":  # Qwen3 on llama.cpp or vLLM
            body["chat_template_kwargs"] = {"enable_thinking": False}
        if tools:
            body["tools"] = tools
        if schema:
            body["response_format"] = {"type": "json_schema",
                                       "json_schema": {"name": "answer", "schema": schema, "strict": True}}
        t0 = time.perf_counter()  # retries count in the reported latency
        r = self._post(body)
        data = r.json()
        usage = data.get("usage") or {}
        return Reply(data["choices"][0]["message"], usage.get("prompt_tokens", 0),
                     usage.get("completion_tokens", 0), time.perf_counter() - t0)

    def _post(self, body: dict, attempts: int = 3) -> httpx.Response:
        """Retry timeouts, connection errors and overload. Other errors are raised at once."""
        for i in range(1, attempts + 1):
            try:
                r = self.http.post("/chat/completions", json=body)
                if i == attempts or r.status_code not in (429, 502, 503, 504):
                    r.raise_for_status()
                    return r
            except httpx.TransportError:
                if i == attempts:
                    raise
            time.sleep(self.retry_wait_s * i)
        raise AssertionError("unreachable")
