"""FastAPI control plane. Every inference passes through here.

Build with create_app(). Run as a server with:
    uvicorn lighthouse_control.api:create_app --factory
"""

from __future__ import annotations

import logging
import uuid

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import sessionmaker

from .audit import audit_metrics, list_audit, record_audit
from .config import Settings, get_settings
from .db import init_db, make_engine, make_session_factory
from .guardrails import catalog as guardrail_catalog
from .guardrails import scan_input, scan_output
from .killswitch import KillSwitch
from .litellm_client import InferenceClient, LiteLLMClient
from .registry import list_models, seed_defaults
from .router import COST_RATES, TASK_ROUTES, choose_model, estimate_cost
from .telemetry import current_trace_id, setup_telemetry

logger = logging.getLogger("lighthouse.api")


class InferenceRequest(BaseModel):
    agent_id: str
    task_type: str
    prompt: str


class KillSwitchRequest(BaseModel):
    action: str  # trip | reset
    reason: str = "tripped"


def create_app(
    *,
    redis_client=None,
    session_factory: sessionmaker | None = None,
    litellm: InferenceClient | None = None,
    settings: Settings | None = None,
) -> FastAPI:
    settings = settings or get_settings()
    if session_factory is None:
        engine = make_engine(settings.database_url)
        init_db(engine)
        session_factory = make_session_factory(engine)
    if redis_client is None:
        import redis

        redis_client = redis.Redis.from_url(settings.redis_url, decode_responses=True)
    if litellm is None:
        litellm = LiteLLMClient(settings.litellm_base_url, settings.litellm_api_key)

    killswitch = KillSwitch(redis_client)
    seed_defaults(session_factory)
    app = FastAPI(title="Lighthouse Control Plane")
    setup_telemetry(app, "lighthouse-control")

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok"}

    @app.post("/v1/inference")
    def inference(req: InferenceRequest) -> dict:
        trace_id = current_trace_id() or str(uuid.uuid4())

        if killswitch.is_tripped(req.agent_id):
            record_audit(
                session_factory,
                trace_id=trace_id,
                agent_id=req.agent_id,
                policy_decision="halt",
                detail=killswitch.reason(req.agent_id),
            )
            raise HTTPException(
                status_code=503,
                detail={"trace_id": trace_id, "reason": "agent kill switch is tripped"},
            )

        gin = scan_input(req.prompt)
        if gin.decision in ("block", "quarantine"):
            record_audit(
                session_factory,
                trace_id=trace_id,
                agent_id=req.agent_id,
                policy_decision=gin.decision,
                pii_redacted_count=gin.pii_count,
                detail="; ".join(gin.reasons),
            )
            status = 403 if gin.decision == "block" else 422
            raise HTTPException(status_code=status, detail={"trace_id": trace_id, "reasons": gin.reasons})

        model = choose_model(req.task_type)
        result = litellm.complete(
            model,
            req.prompt,
            metadata={
                "trace_id": trace_id,
                "generation_name": "lighthouse-inference",
                "tags": ["lighthouse", req.task_type],
            },
        )

        gout = scan_output(result["content"])
        if gout.decision == "block":
            record_audit(
                session_factory,
                trace_id=trace_id,
                agent_id=req.agent_id,
                model_id=model,
                policy_decision="block",
                detail="output: " + "; ".join(gout.reasons),
            )
            raise HTTPException(
                status_code=502, detail={"trace_id": trace_id, "reasons": gout.reasons}
            )

        record_audit(
            session_factory,
            trace_id=trace_id,
            agent_id=req.agent_id,
            model_id=model,
            policy_decision="allow",
            pii_redacted_count=gin.pii_count,
            detail=f"task={req.task_type}",
        )
        logger.info("inference allowed: agent=%s model=%s", req.agent_id, model)
        return {
            "trace_id": trace_id,
            "model_id": model,
            "content": result["content"],
            "decision": "allow",
            "cost_estimate": estimate_cost(model, result.get("tokens", 0)),
        }

    @app.post("/v1/killswitch/{agent_id}")
    def killswitch_ctl(agent_id: str, req: KillSwitchRequest) -> dict:
        if req.action == "trip":
            killswitch.trip(agent_id, req.reason)
        elif req.action == "reset":
            killswitch.reset(agent_id)
        else:
            raise HTTPException(status_code=400, detail="action must be 'trip' or 'reset'")
        return {"agent_id": agent_id, "tripped": killswitch.is_tripped(agent_id)}

    @app.get("/v1/registry")
    def registry() -> dict:
        return {"models": list_models(session_factory)}

    @app.get("/v1/audit")
    def audit_trail(limit: int = 20, trace_id: str | None = None) -> dict:
        return {"entries": list_audit(session_factory, min(max(limit, 1), 200), trace_id)}

    @app.get("/v1/metrics")
    def metrics() -> dict:
        m = audit_metrics(session_factory)
        m["cost_rates"] = COST_RATES
        m["routes"] = TASK_ROUTES
        return m

    @app.get("/v1/guardrails")
    def guardrails() -> dict:
        return {"guardrails": guardrail_catalog()}

    @app.get("/v1/killswitch/{agent_id}")
    def killswitch_state(agent_id: str) -> dict:
        return {
            "agent_id": agent_id,
            "tripped": killswitch.is_tripped(agent_id),
            "reason": killswitch.reason(agent_id),
        }

    return app
