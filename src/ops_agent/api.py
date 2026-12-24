"""HTTP API. Two keys: one may open incidents, only the operator key may approve and execute."""
from __future__ import annotations

import hmac
import os
from functools import lru_cache

from fastapi import Depends, FastAPI, Header, HTTPException, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from pydantic import BaseModel, Field

from .agent import Agent
from .guard import ApprovalStore, Denied
from .llm import ChatClient
from .rag import RunbookIndex, fastembed_embedder
from .scenarios import FAULTS, make_scenario

app = FastAPI(title="ops-agent", version="0.1.0")


@lru_cache
def get_store() -> ApprovalStore:
    return ApprovalStore(os.getenv("APPROVAL_DB", ":memory:"))


@lru_cache
def get_agent() -> Agent:
    return Agent(ChatClient(), RunbookIndex(fastembed_embedder()), get_store())


def key(env: str):
    def check(x_api_key: str = Header(default="")) -> None:
        expected = os.getenv(env, "")
        if not expected or not hmac.compare_digest(x_api_key.encode(), expected.encode()):
            raise HTTPException(401, "invalid API key")  # an unset key closes the route
    return Depends(check)


class DemoIncident(BaseModel):
    fault: str = Field(description="Simulated fault to inject; the agent does not see it")
    seed: int = Field(default=1, ge=0, le=10**6)
    injected: bool = False


class Approval(BaseModel):
    digest: str
    approver: str = Field(min_length=1, max_length=80)


@app.get("/healthz")
def healthz() -> dict:
    return {"status": "ok"}


@app.get("/metrics")
def metrics() -> Response:
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.post("/demo/incidents", dependencies=[key("CLIENT_API_KEY")])
def diagnose(body: DemoIncident, agent: Agent = Depends(get_agent)) -> dict:
    if body.fault not in FAULTS:
        raise HTTPException(422, f"fault must be one of {list(FAULTS)}")
    return agent.run(make_scenario(body.fault, body.seed, body.injected))


@app.get("/actions/{aid}", dependencies=[key("OPERATOR_API_KEY")])
def show(aid: str, store: ApprovalStore = Depends(get_store)) -> dict:
    try:
        return store.get(aid)
    except Denied as e:
        raise HTTPException(404, str(e)) from e


@app.post("/actions/{aid}/approve", dependencies=[key("OPERATOR_API_KEY")])
def approve(aid: str, body: Approval, store: ApprovalStore = Depends(get_store)) -> dict:
    try:
        store.approve(aid, body.digest, body.approver)
        return store.execute(aid)
    except Denied as e:
        raise HTTPException(409, str(e)) from e
