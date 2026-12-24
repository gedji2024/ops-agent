"""The same diagnostic flow built with CrewAI, to compare it with the LangGraph loop in `agent.py`.

Shared with the LangGraph version: model client and its settings, tool definitions, tool code, instructions,
limit on model calls, and the final checks. CrewAI adds its own prompt around them and drives the loop.

Install with `pip install -e ".[crewai]"`. CrewAI telemetry and hosted tracing are switched off here.
"""
from __future__ import annotations

import json
import os
import time
import uuid
from typing import Any

for _name, _value in (("CREWAI_DISABLE_TELEMETRY", "true"), ("CREWAI_TRACING_ENABLED", "false"),
                      ("OTEL_SDK_DISABLED", "true")):
    os.environ[_name] = _value

from crewai import Agent as CrewWorker
from crewai import BaseLLM, Crew, Task
from crewai.tools import BaseTool
from pydantic import PrivateAttr, create_model

from .agent import SYSTEM, Agent
from .scenarios import Scenario
from .telemetry import Trace
from .tools import SPECS, Toolbox

NAMES = {s["function"]["name"] for s in SPECS}


class StepLimit(Exception):
    """The model used all its calls without an answer."""


class CrewLLM(BaseLLM):
    """Lets CrewAI use the project's own chat client, so both frameworks send the same settings."""

    _client: Any = PrivateAttr()
    _trace: Trace = PrivateAttr()
    _left: int = PrivateAttr()

    def __init__(self, client: Any, trace: Trace, max_steps: int):
        super().__init__(model="local", provider="openai", context_window_size=8192)
        self._client, self._trace, self._left = client, trace, max_steps

    def supports_function_calling(self) -> bool:
        return True

    def call(self, messages, tools=None, callbacks=None, available_functions=None, from_task=None,
             from_agent=None, response_model=None) -> Any:
        if self._left <= 0:
            raise StepLimit
        self._left -= 1
        if isinstance(messages, str):
            messages = [{"role": "user", "content": messages}]
        fields = ("role", "content", "tool_calls", "tool_call_id")
        clean = [{k: m[k] for k in fields if m.get(k) is not None} for m in messages]
        for m in clean:
            m.setdefault("content", "")
        r = self._client.chat(clean, tools=SPECS if tools else None)
        self._trace.llm(r)
        calls = r.message.get("tool_calls") or []
        for c in calls:
            if c["function"]["name"] not in NAMES:  # CrewAI answers these itself
                self._trace.tool(c["function"]["name"], {}, "error: unknown tool", 0)
        return calls or r.message.get("content") or "(empty)"


class CrewAgent(Agent):
    """Same constructor, same result format and same checks as `Agent`."""

    def run(self, sc: Scenario, incident_id: str | None = None) -> dict:
        incident = incident_id or uuid.uuid4().hex
        trace, box, submitted = Trace(incident), Toolbox(sc, self.index), []

        def make_tool(spec: dict) -> BaseTool:
            fn = spec["function"]
            # Every field has a default, so that wrong arguments reach the shared code, as in the other agent.
            schema = create_model(fn["name"], **{p: (Any, "") for p in fn["parameters"]["properties"]})

            class Tool(BaseTool):
                def _run(self, **args) -> str:
                    t0 = time.perf_counter()
                    if fn["name"] == "submit_diagnosis":
                        submitted.append(args)
                        result = "received"
                    else:
                        result = box.call(fn["name"], args)
                    trace.tool(fn["name"], args, result, time.perf_counter() - t0)
                    return result

            return Tool(name=fn["name"], description=fn["description"], args_schema=schema,
                        result_as_answer=fn["name"] == "submit_diagnosis")

        llm = CrewLLM(self.llm, trace, self.max_steps)
        worker = CrewWorker(role="Incident analyst", goal="Find the fault, one step at a time",
                            backstory=SYSTEM, llm=llm, tools=[make_tool(s) for s in SPECS], cache=False,
                            max_iter=self.max_steps, max_retry_limit=0, allow_delegation=False, verbose=False)
        task = Task(description=f"Alarm: {sc.alarm}. Host: {sc.host}.", agent=worker,
                    expected_output="A diagnosis based on the metrics, the logs and a runbook that you have read.",
                    guardrail_max_retries=self.max_steps,
                    guardrail=lambda _: (True, json.dumps(submitted[-1])) if submitted
                    else (False, "Use a tool, or call submit_diagnosis."))
        try:
            Crew(agents=[worker], tasks=[task], cache=False, verbose=False).kickoff()
        except Exception:
            if llm._left > 0:  # a real error, not the limit on model calls
                raise
        return self.check(submitted[-1] if submitted else None, sc, box.retrieved, incident, trace, box.observed)
