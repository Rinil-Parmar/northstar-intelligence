"""FastAPI control plane. Every inference passes through here.

Build with create_app(). Run as a server with:
    uvicorn lighthouse_control.api:create_app --factory
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Generator, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal

import httpx
from fastapi import FastAPI, HTTPException, Response
from northstar_contracts import DocumentScanRequest, DocumentScanResult, InferenceRequest
from northstar_contracts.identity import current_identity, protect
from pydantic import BaseModel, Field
from redis.exceptions import RedisError
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import sessionmaker

from .agent_inventory import list_registered, seed_agents
from .ai_check import MODEL as AI_CHECK_MODEL
from .ai_check import UnclearVerdict, classify
from .audit import (
    agent_ids_seen,
    audit_metrics,
    count_audit,
    list_audit,
    month_of,
    record_audit,
    spent_this_month,
)
from .budget import limit_now
from .changes import AGENT, GUARDRAIL, ChangeError, ControlChanges
from .config import Settings, get_settings
from .db import AUDIT_CHAIN, init_db, make_engine, make_session_factory
from .evidence_routes import TEST_RUNNER, add_evidence_routes
from .guardrail_registry import GuardrailRegistry, seed_guardrails
from .killswitch import KillSwitch
from .litellm_client import InferenceClient, LiteLLMClient, ModelStreamError
from .pillars import HttpPillars, Pillars
from .ratelimit import within_rate
from .registry import list_models, seed_defaults
from .router import COST_RATES, TASK_ROUTES, choose_model, price
from .streaming import EventStream, OutputBlocked, release_checked, sse
from .telemetry import current_trace_id, setup_telemetry

logger = logging.getLogger("lighthouse.api")


@dataclass(frozen=True)
class Admitted:
    """A request that passed every check: what the model may see, and what the checks themselves used."""

    prompt: str
    pii_masked: int
    tokens: int = 0
    cost_usd: float = 0.0


class ChangeDecisionRequest(BaseModel):
    action: Literal["approve", "reject"]


class BudgetRequest(BaseModel):
    tokens: int = Field(gt=0, le=10**12)
    reason: str = Field(max_length=500)


class KillSwitchRequest(BaseModel):
    action: Literal["trip", "reset"]
    reason: str = ""


class GuardrailTestRequest(BaseModel):
    prompt: str


class GuardrailToggleRequest(BaseModel):
    enabled: bool
    note: str = ""


def _compliance_officer() -> str:
    """The signed-in user's email, if they may change a control. The name on the audit row comes from
    here, never from the request body, so a change cannot be made in somebody else's name."""
    who = current_identity()
    if "Compliance" not in who.roles:
        logger.warning("refused a control change by %s: not in Compliance", who.email)
        raise HTTPException(status_code=403, detail="Only Compliance can change a control.")
    return who.email


def _estimate_tokens(*parts: str) -> int:
    """Fallback token count when the proxy reports no usage: roughly 4 characters per token."""
    return max(1, sum(len(p) for p in parts) // 4)


def create_app(
    *,
    redis_client=None,
    session_factory: sessionmaker | None = None,
    litellm: InferenceClient | None = None,
    settings: Settings | None = None,
    pillars: Pillars | None = None,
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

    killswitch = KillSwitch(redis_client, session_factory)
    seed_defaults(session_factory)
    seed_agents(session_factory)
    seed_guardrails(session_factory)
    guard = GuardrailRegistry(session_factory)
    app = FastAPI(title="Lighthouse Control Plane")
    protect(app)
    setup_telemetry(app, "lighthouse-control")

    changes = ControlChanges(session_factory, guard, killswitch, settings.token_budget)
    pillars = pillars or HttpPillars(settings.harbour_url, settings.navigator_url)
    add_evidence_routes(app, session_factory, changes, killswitch, pillars)

    def propose(kind: str, target: str, turn_on: bool, reason: str) -> dict:
        trace_id = current_trace_id() or str(uuid.uuid4())
        actor = current_identity().email
        try:
            return changes.propose(kind, target, turn_on, actor=actor, reason=reason, trace_id=trace_id)
        except ChangeError as e:
            raise HTTPException(e.status_code, detail={"trace_id": trace_id, "reasons": [e.reason]}) from e

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok"}

    def warn_once(limit: int, used: int) -> None:
        """One line in the log for each month and limit, for whoever watches the logs. The screens show it too."""
        key = f"budget-warned:{datetime.now(UTC):%Y-%m}:{limit}"
        try:
            first = redis_client.set(key, 1, nx=True, ex=60 * 60 * 24 * 32)
        except RedisError:
            return  # a warning is not worth stopping a request for
        if first:
            logger.warning("monthly AI budget is running low: used=%s limit=%s", used, limit)

    def admit(req: InferenceRequest, trace_id: str) -> Admitted:
        """Every check that runs before a model is called, whichever way the answer is delivered."""
        if killswitch.is_tripped(req.agent_id):
            try:
                record_audit(
                    session_factory,
                    trace_id=trace_id,
                    agent_id=req.agent_id,
                    policy_decision="halt",
                    detail=killswitch.state(req.agent_id)["reason"],
                )
            except SQLAlchemyError:
                # The database is what failed: refuse the request anyway and leave it in the log stream.
                logger.exception("halted %s but could not write the audit row", req.agent_id)
            raise HTTPException(
                status_code=503,
                detail={"trace_id": trace_id, "reason": "This agent is stopped. Compliance can restart it."},
            )

        # The person comes first: what is refused here must not count against the agent, or one busy person could
        # still use it up for everyone. The test scripts send more than a person does, and no user has their role.
        who = current_identity()
        limits = [(f"agent:{req.agent_id}", settings.rate_limit_per_min, "this agent")]
        if TEST_RUNNER not in who.roles:
            limits.insert(0, (f"person:{who.email}", settings.rate_limit_per_person, "one person"))
        for caller, limit, whose in limits:
            if not within_rate(redis_client, caller, limit):
                logger.warning("rate limit hit: %s limit=%s/min", caller, limit)
                reason = f"Rate limit reached ({limit} requests a minute for {whose}). Try again in a minute."
                raise HTTPException(status_code=429, detail={"trace_id": trace_id, "reasons": [reason]})

        with session_factory() as s:
            budget = limit_now(s, settings.token_budget)
        used = spent_this_month(session_factory)[0] if budget.tokens else 0
        if budget.low(used):
            warn_once(budget.tokens, used)
        if budget.used_up(used):
            record_audit(
                session_factory,
                trace_id=trace_id,
                agent_id=req.agent_id,
                policy_decision="budget",
                detail=f"monthly token budget of {budget.tokens:,} exhausted",
            )
            raise HTTPException(
                status_code=429,
                detail={
                    "trace_id": trace_id,
                    "reasons": [
                        "The AI budget for this month is used up. It starts again on "
                        f"{month_of(datetime.now(UTC))[1]:%B} 1. Finance can ask for more in Lighthouse."
                    ],
                },
            )

        gin = guard.scan_input(req.prompt, req.question)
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

        prompt, masked = guard.mask(req.prompt)
        if not guard.is_on("ai_check"):
            return Admitted(prompt, masked)
        asked, _ = guard.mask(req.prompt if req.question is None else req.question)
        try:
            verdict = classify(litellm, asked, metadata=call_metadata(req, trace_id, "ai-check"))
        except (httpx.HTTPError, UnclearVerdict) as e:
            # Compliance asked for this check, so a question it could not read does not go through.
            logger.exception("the AI check failed: agent=%s", req.agent_id)
            record_audit(
                session_factory,
                trace_id=trace_id,
                agent_id=req.agent_id,
                policy_decision="block",
                detail="the AI check could not run",
            )
            reason = "The safety check could not run, so your question was not sent. Try again."
            raise HTTPException(status_code=502, detail={"trace_id": trace_id, "reasons": [reason]}) from e
        if verdict.reason:
            record_audit(
                session_factory,
                trace_id=trace_id,
                agent_id=req.agent_id,
                model_id=AI_CHECK_MODEL,
                policy_decision="block",
                pii_redacted_count=masked,
                detail=f"AI check: {verdict.reason}",
                tokens=verdict.tokens,
                cost_usd=verdict.cost_usd,
            )
            raise HTTPException(status_code=403, detail={"trace_id": trace_id, "reasons": [verdict.reason]})
        return Admitted(prompt, masked, verdict.tokens, verdict.cost_usd)

    def call_metadata(req: InferenceRequest, trace_id: str, name: str = "inference") -> dict:
        return {
            "trace_id": trace_id,
            "generation_name": f"lighthouse-{name}",
            "tags": ["lighthouse", req.task_type],
        }

    @app.post("/v1/inference")
    def inference(req: InferenceRequest) -> dict:
        trace_id = current_trace_id() or str(uuid.uuid4())
        gin = admit(req, trace_id)
        model = choose_model(req.task_type)
        result = litellm.complete(model, gin.prompt, metadata=call_metadata(req, trace_id))

        # Priced before the output check: a blocked answer was still paid for.
        prompt_tokens = int(result.get("prompt_tokens", 0))
        completion_tokens = int(result.get("completion_tokens", 0))
        tokens = int(result.get("tokens", 0)) or _estimate_tokens(gin.prompt, result["content"])
        cost = price(model, prompt_tokens, completion_tokens, tokens) + gin.cost_usd
        tokens += gin.tokens

        gout = guard.scan_output(result["content"])
        if gout.decision == "block":
            record_audit(
                session_factory,
                trace_id=trace_id,
                agent_id=req.agent_id,
                model_id=model,
                policy_decision="block",
                detail="output: " + "; ".join(gout.reasons),
                tokens=tokens,
                cost_usd=cost,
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
            pii_redacted_count=gin.pii_masked,
            detail=f"task={req.task_type}",
            tokens=tokens,
            cost_usd=cost,
        )
        logger.info("inference allowed: agent=%s model=%s usage=%s", req.agent_id, model, tokens)
        return {
            "trace_id": trace_id,
            "model_id": model,
            "content": result["content"],
            "decision": "allow",
            "tokens": tokens,
            "cost_estimate": cost,
        }

    @app.post("/v1/inference/stream")
    def inference_stream(req: InferenceRequest) -> EventStream:
        # Refusals happen here, before the stream opens, so they keep their normal HTTP status.
        trace_id = current_trace_id() or str(uuid.uuid4())
        gin = admit(req, trace_id)
        model = choose_model(req.task_type)

        def events() -> Generator[str]:
            written: list[str] = []
            usage: dict = {}

            def pieces() -> Iterator[str]:
                for chunk in litellm.stream(model, gin.prompt, metadata=call_metadata(req, trace_id)):
                    if "content" in chunk:
                        written.append(chunk["content"])
                        yield chunk["content"]
                    else:
                        usage.update(chunk)

            def record(decision: str, detail: str) -> float:
                # The usage only arrives at the end, so an answer cut short is charged on an estimate.
                tokens = int(usage.get("tokens", 0)) or _estimate_tokens(gin.prompt, *written)
                cost = price(
                    model, int(usage.get("prompt_tokens", 0)), int(usage.get("completion_tokens", 0)), tokens
                ) + gin.cost_usd
                tokens += gin.tokens
                record_audit(
                    session_factory,
                    trace_id=trace_id,
                    agent_id=req.agent_id,
                    model_id=model,
                    policy_decision=decision,
                    pii_redacted_count=gin.pii_masked,
                    detail=detail,
                    tokens=tokens,
                    cost_usd=cost,
                )
                logger.info("stream %s: agent=%s model=%s usage=%s", decision, req.agent_id, model, tokens)
                return cost

            def failed(reasons: list[str]) -> str:
                return sse({"type": "error", "status_code": 502, "trace_id": trace_id, "reasons": reasons})

            task = f"task={req.task_type}"
            try:
                for text in release_checked(pieces(), guard.scan_output):
                    yield sse({"type": "delta", "text": text})
            except OutputBlocked as e:
                record("block", "output: " + "; ".join(e.reasons))
                yield failed(e.reasons)
                return
            except (httpx.HTTPError, ModelStreamError, ValueError):
                logger.exception("the model stream failed: agent=%s model=%s", req.agent_id, model)
                if written:
                    record("allow", f"{task}; the model failed part way, usage estimated")
                yield failed([])
                return
            except GeneratorExit:
                record("allow", f"{task}; stopped by the reader, usage estimated")
                raise
            cost = record("allow", task)
            yield sse(
                {
                    "type": "done",
                    "trace_id": trace_id,
                    "model_id": model,
                    "decision": "allow",
                    "cost_estimate": cost,
                }
            )

        return EventStream(events())

    @app.post("/v1/killswitch/{agent_id}")
    def killswitch_ctl(agent_id: str, req: KillSwitchRequest, response: Response) -> dict:
        # Stopping takes effect at once. Restarting is only a request until a second officer approves it.
        actor, reason = _compliance_officer(), req.reason.strip()
        if not reason:
            raise HTTPException(status_code=400, detail="a reason is required")
        trace_id = current_trace_id() or str(uuid.uuid4())
        if req.action == "reset":
            response.status_code = 202
            return {"change": propose(AGENT, agent_id, True, reason)}
        try:
            killswitch.trip(agent_id, actor=actor, reason=reason, trace_id=trace_id)
        except (SQLAlchemyError, RedisError) as e:
            logger.exception("kill switch %s failed for %s", req.action, agent_id)
            raise HTTPException(status_code=503, detail="the change could not be saved") from e
        logger.info("kill switch %s: agent=%s by %s", req.action, agent_id, actor)
        return killswitch.state(agent_id)

    @app.get("/v1/registry")
    def registry() -> dict:
        return {"models": list_models(session_factory)}

    @app.get("/v1/agents")
    def agents() -> dict:
        # The agent inventory: who owns each agent and its live kill-switch state, plus any agent id
        # seen acting on the platform that is not registered (a governance finding).
        # Retired ids stay known, so their old audit rows are not a finding, but they no longer run.
        inventory = list_registered(session_factory)
        registered = [a for a in inventory if a["status"] != "retired"]
        for a in registered:
            a["tripped"] = killswitch.is_tripped(a["agent_id"])
            a["registered"] = True
        known = {a["agent_id"] for a in inventory}
        unregistered = [
            {"agent_id": aid, "tripped": killswitch.is_tripped(aid), "registered": False}
            for aid in sorted(set(agent_ids_seen(session_factory)) - known)
        ]
        return {"agents": registered, "unregistered": unregistered}

    @app.get("/v1/audit")
    def audit_trail(
        limit: int = 20, trace_id: str | None = None, offset: int = 0, stopped: bool = False
    ) -> dict:
        limit = min(max(limit, 1), 200)
        offset = max(offset, 0)
        return {
            "entries": list_audit(session_factory, limit, trace_id, offset, stopped),
            "total": count_audit(session_factory, trace_id, stopped),
            "limit": limit,
            "offset": offset,
        }

    @app.get("/v1/metrics")
    def metrics() -> dict:
        m = audit_metrics(session_factory)
        m["cost_rates"] = COST_RATES
        m["routes"] = TASK_ROUTES
        m.pop("tokens_by_model", None)
        # Spend is the sum of each request's real priced cost (audit_metrics["cost_usd"]), not a blended
        # estimate. The limit is the normal one, or a raise that two people agreed on for this month.
        with session_factory() as s:
            budget = limit_now(s, settings.token_budget)
        m["token_budget"] = budget.tokens
        m["tokens_remaining"] = max(budget.tokens - m["tokens_used"], 0)
        m["budget_low"] = budget.low(m["tokens_used"])
        m["budget_raised"] = (
            {"normal": budget.normal, "asked_by": budget.asked_by, "approved_by": budget.approved_by}
            if budget.asked_by
            else None
        )
        m["budget_resets_on"] = month_of(datetime.now(UTC))[1].date().isoformat()
        m["rate_limit_per_min"] = settings.rate_limit_per_min
        m["rate_limit_per_person"] = settings.rate_limit_per_person
        return m

    @app.get("/v1/guardrails")
    def guardrails() -> dict:
        # The live registry: every guard with its enabled state and version, not just the code catalog.
        return {"guardrails": guard.list_rules()}

    @app.post("/v1/guardrails/test")
    def guardrails_test(req: GuardrailTestRequest) -> dict:
        # Run the real input scanner (respecting current toggles) so an operator sees how a prompt is
        # judged, and why.
        r = guard.scan_input(req.prompt)
        return {"decision": r.decision, "reasons": r.reasons, "pii_count": r.pii_count}

    @app.post("/v1/guardrails/document", response_model=DocumentScanResult)
    def scan_document(req: DocumentScanRequest) -> DocumentScanResult:
        # Harbour asks this before it stores a document. Harbour writes the audit row: it knows the document.
        r = guard.scan_document(req.content)
        return DocumentScanResult(decision=r.decision, reasons=r.reasons)

    @app.patch("/v1/guardrails/{key}", status_code=202)
    def guardrail_toggle(key: str, req: GuardrailToggleRequest) -> dict:
        # Nothing changes yet: a second Compliance officer has to approve it.
        _compliance_officer()
        reason = req.note.strip()
        if not reason:
            raise HTTPException(status_code=400, detail="a reason is required")
        return {"change": propose(GUARDRAIL, key, req.enabled, reason)}

    @app.post("/v1/budget/requests", status_code=202)
    def raise_budget(req: BudgetRequest) -> dict:
        # Nothing changes yet: someone in Compliance, and not the person who asked, has to approve it.
        who, trace_id = current_identity(), current_trace_id() or str(uuid.uuid4())
        if "Finance" not in who.roles:
            logger.warning("refused a budget request by %s: not in Finance", who.email)
            reasons = ["Only Finance can ask for more budget."]
            raise HTTPException(403, detail={"trace_id": trace_id, "reasons": reasons})
        if not (reason := req.reason.strip()):
            raise HTTPException(422, detail={"trace_id": trace_id, "reasons": ["Say why more is needed."]})
        try:
            return {"change": changes.propose_budget(req.tokens, actor=who.email, reason=reason, trace_id=trace_id)}
        except ChangeError as e:
            raise HTTPException(e.status_code, detail={"trace_id": trace_id, "reasons": [e.reason]}) from e

    @app.get("/v1/changes")
    def list_changes(pending: bool = True, limit: int = 20, offset: int = 0) -> dict:
        return changes.list(current_identity().email, pending, min(max(limit, 1), 200), max(offset, 0))

    @app.post("/v1/changes/{change_id}/decide")
    def decide_change(change_id: str, req: ChangeDecisionRequest) -> dict:
        actor = current_identity().email
        if req.action == "approve" or changes.asked_by(change_id) != actor:  # anyone may take back their own
            _compliance_officer()
        trace_id = current_trace_id() or str(uuid.uuid4())
        try:
            return changes.decide(change_id, req.action == "approve", actor=actor, trace_id=trace_id)
        except ChangeError as e:
            raise HTTPException(e.status_code, detail={"trace_id": trace_id, "reasons": [e.reason]}) from e
        except (SQLAlchemyError, RedisError) as e:
            logger.exception("change %s could not be saved", change_id)
            raise HTTPException(status_code=503, detail="the change could not be saved") from e

    @app.get("/v1/audit/traces")
    def audit_traces(limit: int = 500) -> dict:
        """The newest requests, one entry each, for the trace list in Observability."""
        return {"traces": AUDIT_CHAIN.traces(session_factory, min(max(limit, 1), 500))}

    @app.get("/v1/audit/verify")
    def verify_audit() -> dict:
        # Reads the whole log, so it is for Compliance and not something a page calls on its own.
        _compliance_officer()
        return AUDIT_CHAIN.verify(session_factory)

    @app.get("/v1/killswitch/{agent_id}")
    def killswitch_state(agent_id: str) -> dict:
        return killswitch.state(agent_id)

    return app
