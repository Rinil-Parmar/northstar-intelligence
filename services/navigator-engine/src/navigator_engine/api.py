"""FastAPI surface for Navigator.

Build with create_app(). Run as a server with:
    uvicorn navigator_engine.api:create_app --factory
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Generator
from datetime import date
from itertools import pairwise
from textwrap import shorten

import httpx
from fastapi import Depends, FastAPI, HTTPException
from northstar_contracts import AskRequest, AskResponse
from northstar_contracts.evidence import PillarEvidence, whole_days
from northstar_contracts.identity import current_identity, current_user, protect
from northstar_contracts.pii import mask_pii
from sqlalchemy.orm import sessionmaker

from . import agent_store, store
from .access import answer_refusals
from .agents.registry import AGENTS
from .agents.service import AgentService
from .checkpoints import make_checkpointer
from .clients import HarbourClient, InferenceGateway, LighthouseClient, LighthouseError, RetrievalClient
from .config import Settings, get_settings
from .credit_routes import add_credit_routes
from .db import init_db, make_engine, make_session_factory
from .evidence import evidence
from .models import (
    AgentInfo,
    AgentResumeRequest,
    AgentRunRequest,
    AgentRunResponse,
    CreateNotebookRequest,
    NotebookAskRequest,
    NotebookAskResponse,
    NotebookDetail,
    NotebookSummary,
    UpdateNotebookRequest,
)
from .page_routes import add_page_routes
from .pipeline import Reading, Turn, run_ask, stream_ask
from .streaming import EventStream, sse
from .telemetry import current_trace_id, setup_telemetry

logger = logging.getLogger("navigator.api")

# The name questions run under at Lighthouse; an agent runs under its own key. The server sets it, never
# the caller, because the stop switch works by name.
NOTEBOOK_ASSISTANT = "notebook-assistant"


def _unanswered(e: LighthouseError | httpx.HTTPError) -> tuple[int, str, str]:
    """Why a question got no answer, as (HTTP status, message status, what the user reads)."""
    if isinstance(e, LighthouseError) and e.reasons:
        if e.status_code == 503:
            return 503, "halted", "This assistant is stopped, so your question was not sent to the AI."
        if e.status_code == 429:
            return 429, "throttled", "; ".join(e.reasons)
        return e.status_code, "blocked", "; ".join(e.reasons)
    return 502, "failed", "Your question was not answered because a service did not respond. Try again."


def create_app(
    *,
    retrieval: RetrievalClient | None = None,
    inference: InferenceGateway | None = None,
    session_factory: sessionmaker | None = None,
    settings: Settings | None = None,
) -> FastAPI:
    settings = settings or get_settings()
    retrieval = retrieval or HarbourClient(settings.harbour_base_url)
    inference = inference or LighthouseClient(settings.lighthouse_base_url)
    if session_factory is None:
        engine = make_engine(settings.database_url)
        init_db(engine)
        session_factory = make_session_factory(engine)
    agents = AgentService(retrieval, inference, AGENTS, make_checkpointer(session_factory))

    app = FastAPI(title="Navigator Engine")
    protect(app)
    setup_telemetry(app, "navigator-engine")

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok"}

    @app.post("/v1/ask", response_model=AskResponse)
    def ask(req: AskRequest) -> AskResponse:
        try:
            req = req.model_copy(update={"agent_id": NOTEBOOK_ASSISTANT})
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

    def with_access(run: dict) -> dict:
        """Add who has to sign the run off, and whether that can be the person asking."""
        me, key = current_identity(), run["agent_key"]
        role = agents.approver_role(key) if key in agents else None
        can = run["status"] == "awaiting_human" and role in me.roles and run["owner"] != me.email
        return run | {"approver_role": role, "can_decide": can}

    # Agent runs persist to nav_agent_run (T-033) with the person who started each one and the person who
    # decided it, both from the signed identity. They are never the same person.
    @app.post("/v1/agents/{key}/run", response_model=AgentRunResponse)
    def run_agent(key: str, req: AgentRunRequest, owner: str = Depends(current_user)) -> AgentRunResponse:
        if key not in agents:
            raise HTTPException(status_code=404, detail={"reasons": [f"unknown agent '{key}'"]})
        # A run is saved with its inputs, so private data comes out before anything is stored.
        req = req.model_copy(update={"inputs": {k: mask_pii(v)[0] for k, v in req.inputs.items()}})
        try:
            resp = agents.start(key, req)
            agent_store.save_run(session_factory, owner, req.inputs.get("question", ""), resp)
            logger.info("agent run: key=%s status=%s flagged=%s", key, resp.status, resp.flagged)
            return resp
        except LighthouseError as e:
            raise HTTPException(
                status_code=e.status_code, detail={"trace_id": e.trace_id, "reasons": e.reasons}
            ) from e

    @app.post("/v1/agents/{key}/resume", response_model=AgentRunResponse)
    def resume_agent(key: str, req: AgentResumeRequest) -> AgentRunResponse:
        me = current_identity()
        if key not in agents:
            raise HTTPException(status_code=404, detail={"reasons": [f"unknown agent '{key}'"]})
        try:
            resp = agent_store.decide(
                session_factory,
                me.email,
                agents.approver_role(key) in me.roles,
                key,
                req.thread_id,
                lambda: agents.resume(key, req.thread_id, req.decision),
            )
            logger.info("agent resume: key=%s action=%s by=%s", key, req.decision.action, me.email)
            return resp
        except agent_store.RunNotFound as e:
            raise HTTPException(status_code=404, detail={"reasons": [str(e)]}) from e
        except agent_store.OwnRun as e:
            raise HTTPException(status_code=403, detail={"reasons": [str(e)]}) from e
        except agent_store.RunNotPending as e:
            raise HTTPException(status_code=409, detail={"reasons": [str(e)]}) from e
        except LighthouseError as e:
            raise HTTPException(
                status_code=e.status_code, detail={"trace_id": e.trace_id, "reasons": e.reasons}
            ) from e

    @app.get("/v1/agents/runs")
    def list_agent_runs(owner: str = Depends(current_user), limit: int = 50, offset: int = 0) -> dict:
        return {
            "runs": [with_access(r) for r in agent_store.list_runs(session_factory, owner, limit, offset)],
            "total": agent_store.count_runs(session_factory, owner),
        }

    @app.get("/v1/agents/reviews")
    def list_reviews(limit: int = 50) -> dict:
        # Runs other people started that this person can sign off.
        me = current_identity()
        found = agent_store.list_reviews(session_factory, me.email, agents.signed_off_by(me.roles), limit)
        return {**found, "runs": [with_access(r) for r in found["runs"]]}

    @app.get("/v1/agents/runs/{run_id}")
    def get_agent_run(run_id: str) -> dict:
        me = current_identity()
        run = agent_store.get_run(session_factory, me.email, agents.signed_off_by(me.roles), run_id)
        if run is None:
            raise HTTPException(status_code=404, detail={"reasons": ["run not found"]})
        return with_access(run)

    # --- Notebooks (T-022): saved, user-scoped conversations. The owner is the user in
    # the signed identity.
    @app.get("/v1/notebooks", response_model=list[NotebookSummary])
    def list_notebooks(owner: str = Depends(current_user)) -> list[dict]:
        return store.list_notebooks(session_factory, owner)

    @app.post("/v1/notebooks", response_model=NotebookSummary)
    def create_notebook(req: CreateNotebookRequest, owner: str = Depends(current_user)) -> dict:
        return store.create_notebook(session_factory, owner, req.title, req.doc_ids)

    @app.get("/v1/notebooks/{nb_id}", response_model=NotebookDetail)
    def get_notebook(nb_id: str, owner: str = Depends(current_user)) -> dict:
        nb = store.get_notebook(session_factory, owner, nb_id)
        if nb is None:
            raise HTTPException(status_code=404, detail={"reasons": ["notebook not found"]})
        return nb

    @app.patch("/v1/notebooks/{nb_id}", response_model=NotebookSummary)
    def update_notebook(
        nb_id: str, req: UpdateNotebookRequest, owner: str = Depends(current_user)
    ) -> dict:
        nb = store.update_notebook(session_factory, owner, nb_id, req.model_dump(exclude_unset=True))
        if nb is None:
            raise HTTPException(status_code=404, detail={"reasons": ["notebook not found"]})
        return nb

    @app.delete("/v1/notebooks/{nb_id}")
    def delete_notebook(nb_id: str, owner: str = Depends(current_user)) -> dict:
        if not store.delete_notebook(session_factory, owner, nb_id):
            raise HTTPException(status_code=404, detail={"reasons": ["notebook not found"]})
        return {"deleted": True}

    def save_question(
        nb_id: str, req: NotebookAskRequest, owner: str
    ) -> tuple[dict, AskRequest, list[Turn]]:
        """Save the question. Returns it, what to ask, and the conversation before it."""
        nb = store.get_notebook(session_factory, owner, nb_id)
        if nb is None:
            raise HTTPException(status_code=404, detail={"reasons": ["notebook not found"]})
        # Save the question first, so it is kept whatever happens to the answer. Private data in it is not.
        question, _ = mask_pii(req.question)
        user_msg = store.add_message(session_factory, nb_id, role="user", content=question)
        # Self-title a fresh notebook from its first question.
        if nb["message_count"] == 0 and nb["title"] == "Untitled notebook":
            title = shorten(question, 60, placeholder="...")  # whole words only
            store.update_notebook(session_factory, owner, nb_id, {"title": title})
        ask_req = AskRequest(
            question=req.question,
            roles=req.roles,
            agent_id=NOTEBOOK_ASSISTANT,
            doc_ids=None if req.everywhere else nb["doc_ids"],
        )
        # Only answered questions: a blocked one must not come back in by being part of the conversation.
        previous = [
            Turn(q["content"], a["content"])
            for q, a in pairwise(nb["messages"])
            if q["role"] == "user" and a["role"] == "assistant" and a["status"] == "answered"
        ]
        return user_msg, ask_req, previous

    def save_answer(nb_id: str, req: AskRequest, answer: AskResponse) -> dict:
        logger.info(
            "notebook ask: nb=%s grounded=%s partial=%s model=%s",
            nb_id,
            answer.grounded,
            answer.partial,
            answer.model_id,
        )
        return store.add_message(
            session_factory,
            nb_id,
            role="assistant",
            content=answer.answer,
            trace_id=answer.trace_id,
            model_id=answer.model_id,
            grounded=answer.grounded,
            partial=answer.partial,
            citations=[c.model_dump() for c in answer.citations],
            scope={
                "doc_ids": req.doc_ids,
                "documents": [d.model_dump() for d in answer.documents],
                "unavailable": answer.unavailable,
            },
        )

    def save_unanswered(nb_id: str, e: LighthouseError | httpx.HTTPError) -> tuple[int, dict]:
        code, status, message = _unanswered(e)
        logger.warning("notebook ask not answered: nb=%s status=%s error=%r", nb_id, status, e)
        return code, store.add_message(
            session_factory,
            nb_id,
            role="assistant",
            content=message,
            trace_id=getattr(e, "trace_id", None) or current_trace_id() or str(uuid.uuid4()),
            status=status,
        )

    @app.post("/v1/notebooks/{nb_id}/ask", response_model=NotebookAskResponse)
    def ask_in_notebook(
        nb_id: str, req: NotebookAskRequest, owner: str = Depends(current_user)
    ) -> dict:
        user_msg, ask_req, previous = save_question(nb_id, req, owner)
        try:
            answer = run_ask(ask_req, retrieval, inference, previous=previous)
        except (LighthouseError, httpx.HTTPError) as e:
            code, msg = save_unanswered(nb_id, e)
            raise HTTPException(
                status_code=code,
                detail={"trace_id": msg["trace_id"], "reasons": [msg["content"]], "saved": True},
            ) from e
        return {"messages": [user_msg, save_answer(nb_id, ask_req, answer)]}

    # The same question, answered as a stream: step events say how far it is, delta events carry checked
    # text, and one done event carries the saved message, whether an answer or the reason there is none.
    @app.post("/v1/notebooks/{nb_id}/ask/stream")
    def stream_in_notebook(
        nb_id: str, req: NotebookAskRequest, owner: str = Depends(current_user)
    ) -> EventStream:
        _, ask_req, previous = save_question(nb_id, req, owner)
        trace_id = current_trace_id() or str(uuid.uuid4())

        def events() -> Generator[str]:
            shown = ""
            message: dict | None = None
            try:
                yield sse({"type": "step", "step": "searching"})
                for item in stream_ask(ask_req, retrieval, inference, previous=previous):
                    if isinstance(item, AskResponse):
                        message = save_answer(nb_id, ask_req, item)
                    elif isinstance(item, Reading):
                        size = {"passages": item.passages, "documents": item.documents}
                        yield sse({"type": "step", "step": "reading", **size})
                    else:
                        shown += item
                        yield sse({"type": "delta", "text": item})
            except (LighthouseError, httpx.HTTPError) as e:
                _, message = save_unanswered(nb_id, e)
            except GeneratorExit:
                # The reader pressed Stop or left. Keep what they saw; half an answer is never grounded.
                logger.info("notebook ask stopped by the reader: nb=%s", nb_id)
                store.add_message(
                    session_factory,
                    nb_id,
                    role="assistant",
                    content=shown.strip(),
                    trace_id=trace_id,
                    status="stopped",
                )
                raise
            yield sse({"type": "done", "message": message})

        return EventStream(events())

    @app.get("/v1/evidence")
    def evidence_for(since: date, until: date) -> PillarEvidence:
        """Lighthouse asks for this when Compliance opens the OSFI E-23 evidence."""
        if "Compliance" not in current_identity().roles:
            raise HTTPException(status_code=403, detail={"reasons": ["Only Compliance can see the evidence."]})
        found = evidence(session_factory, *whole_days(since, until))
        logger.info("evidence given: %s to %s", since, until)
        return found

    answer_refusals(app)
    add_page_routes(app, session_factory, retrieval)
    add_credit_routes(app, session_factory, retrieval, inference)
    return app
