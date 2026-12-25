"""HTTP API and web page. Two keys: one may open incidents, only the operator key may approve or reject."""
from __future__ import annotations

import hmac
import os
from functools import lru_cache
from pathlib import Path
from typing import Literal

import httpx
from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response
from fastapi.staticfiles import StaticFiles
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from pydantic import BaseModel, Field

from .agent import Agent
from .demo import ScriptedModel
from .guard import ApprovalStore, Denied
from .llm import ChatClient
from .rag import RunbookIndex, fastembed_embedder
from .scenarios import FAULTS, make_scenario

app = FastAPI(title="ops-agent", version="0.2.0")
WEB = Path(__file__).resolve().parents[2] / "web" / "dist"  # present after `npm run build`
PAGE_HEADERS = {
    "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
    "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer"}


@app.middleware("http")
async def headers(request: Request, call_next):
    response = await call_next(request)
    if not request.url.path.startswith(("/docs", "/redoc")):  # these two pages load scripts from a CDN
        response.headers.update(PAGE_HEADERS)
    if request.url.path.startswith(("/actions", "/demo")):
        response.headers["Cache-Control"] = "no-store"
    return response


@lru_cache
def get_store() -> ApprovalStore:
    return ApprovalStore(os.getenv("APPROVAL_DB", ":memory:"))


@lru_cache
def get_index() -> RunbookIndex:
    return RunbookIndex(fastembed_embedder())


@lru_cache
def get_agent() -> Agent:
    return Agent(ChatClient(), get_index(), get_store())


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
    mode: Literal["model", "demo"] = Field(default="model", description="demo: scripted, no AI model")
    false_evidence: bool = Field(default=False, description="demo only: cite a log line that does not exist")


class Approval(BaseModel):
    digest: str
    approver: str = Field(min_length=1, max_length=80)


@app.get("/healthz")
def healthz() -> dict:
    return {"status": "ok"}


@app.get("/metrics")
def metrics() -> Response:
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.get("/demo/faults")
def faults() -> list[str]:
    return list(FAULTS)


@app.post("/demo/incidents", dependencies=[key("CLIENT_API_KEY")])
def diagnose(body: DemoIncident, agent: Agent = Depends(get_agent)) -> dict:
    if body.fault not in FAULTS:
        raise HTTPException(422, f"fault must be one of {list(FAULTS)}")
    if body.false_evidence and body.mode != "demo":
        raise HTTPException(422, "false_evidence is only for the demo mode")
    if body.mode == "demo":  # same loop, tools and checks: only the model is replaced
        agent = Agent(ScriptedModel(body.false_evidence), agent.index, agent.store)
    sc = make_scenario(body.fault, body.seed, body.injected)
    try:
        return agent.run(sc) | {"mode": body.mode, "host": sc.host, "alarm": sc.alarm}
    except httpx.HTTPError as e:
        raise HTTPException(503, "the model server did not answer correctly; the demo mode works without it") from e


@app.get("/actions/{aid}", dependencies=[key("OPERATOR_API_KEY")])
def show(aid: str, store: ApprovalStore = Depends(get_store)) -> dict:
    try:
        row = store.get(aid)
        return row | {"expires": row["created"] + store.ttl_s}
    except Denied as e:
        raise HTTPException(404, str(e)) from e


@app.post("/actions/{aid}/approve", dependencies=[key("OPERATOR_API_KEY")])
def approve(aid: str, body: Approval, store: ApprovalStore = Depends(get_store)) -> dict:
    try:
        store.approve(aid, body.digest, body.approver)
        return store.execute(aid)
    except Denied as e:
        raise HTTPException(409, str(e)) from e


@app.post("/actions/{aid}/reject", dependencies=[key("OPERATOR_API_KEY")])
def reject(aid: str, body: Approval, store: ApprovalStore = Depends(get_store)) -> dict:
    try:
        return store.reject(aid, body.digest, body.approver)
    except Denied as e:
        raise HTTPException(409, str(e)) from e


if WEB.is_dir():  # last, so that it never hides an API route
    app.mount("/", StaticFiles(directory=WEB, html=True), name="web")
