"""FastAPI surface for Navigator.

Build with create_app(). Run as a server with:
    uvicorn navigator_engine.api:create_app --factory
"""

from __future__ import annotations

import logging

from fastapi import FastAPI, HTTPException
from northstar_contracts import AskRequest, AskResponse

from .clients import HarbourClient, InferenceGateway, LighthouseClient, LighthouseError, RetrievalClient
from .config import Settings, get_settings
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

    return app
