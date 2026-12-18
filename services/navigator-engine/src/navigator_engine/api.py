"""FastAPI surface for Navigator.

Build with create_app(). Run as a server with:
    uvicorn navigator_engine.api:create_app --factory
"""

from __future__ import annotations

import logging

from fastapi import FastAPI, HTTPException
from northstar_contracts import AskRequest, AskResponse

from .agents.registry import AGENTS
from .agents.service import AgentService
from .clients import HarbourClient, InferenceGateway, LighthouseClient, LighthouseError, RetrievalClient
from .config import Settings, get_settings
from .models import AgentInfo, AgentResumeRequest, AgentRunRequest, AgentRunResponse
from .pipeline import run_ask
from .telemetry import setup_telemetry

logger = logging.getLogger("navigator.api")


def create_app(
    *,
    retrieval: RetrievalClient | None = None,
    inference: InferenceGateway | None = None,
    settings: Settings | None = None,
) -> FastAPI:
    settings = settings or get_settings()
    retrieval = retrieval or HarbourClient(settings.harbour_base_url)
    inference = inference or LighthouseClient(settings.lighthouse_base_url)
    agents = AgentService(retrieval, inference, AGENTS)

    app = FastAPI(title="Navigator Engine")
    setup_telemetry(app, "navigator-engine")

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok"}

    @app.post("/v1/ask", response_model=AskResponse)
    def ask(req: AskRequest) -> AskResponse:
        try:
            resp = run_ask(req, retrieval, inference)
            logger.info("ask resolved: grounded=%s model=%s", resp.grounded, resp.model_id)
            return resp
        except LighthouseError as e:
            # Surface the control-plane decision (kill switch, guardrail) with its trace_id.
            raise HTTPException(
                status_code=e.status_code,
                detail={"trace_id": e.trace_id, "reasons": e.reasons},
            ) from e

    @app.get("/v1/agents", response_model=list[AgentInfo])
    def list_agents() -> list[AgentInfo]:
        return agents.list_agents()

    @app.post("/v1/agents/{key}/run", response_model=AgentRunResponse)
    def run_agent(key: str, req: AgentRunRequest) -> AgentRunResponse:
        if key not in agents:
            raise HTTPException(status_code=404, detail={"reasons": [f"unknown agent '{key}'"]})
        try:
            resp = agents.start(key, req)
            logger.info("agent run: key=%s status=%s flagged=%s", key, resp.status, resp.flagged)
            return resp
        except LighthouseError as e:
            raise HTTPException(
                status_code=e.status_code, detail={"trace_id": e.trace_id, "reasons": e.reasons}
            ) from e

    @app.post("/v1/agents/{key}/resume", response_model=AgentRunResponse)
    def resume_agent(key: str, req: AgentResumeRequest) -> AgentRunResponse:
        if key not in agents:
            raise HTTPException(status_code=404, detail={"reasons": [f"unknown agent '{key}'"]})
        try:
            resp = agents.resume(key, req.thread_id, req.decision)
            logger.info("agent resume: key=%s status=%s action=%s", key, resp.status, req.decision.action)
            return resp
        except LighthouseError as e:
            raise HTTPException(
                status_code=e.status_code, detail={"trace_id": e.trace_id, "reasons": e.reasons}
            ) from e

    return app
