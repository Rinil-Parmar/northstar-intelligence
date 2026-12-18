"""The closed loop: retrieve (Harbour) -> ground -> infer (Lighthouse) -> cited answer.

Governance baked in: retrieval is RBAC-filtered by Harbour, and if the caller is entitled to
no sources we refuse without ever calling a model (no data, no answer).
"""

from __future__ import annotations

import uuid

from northstar_contracts import (
    AskRequest,
    AskResponse,
    Citation,
    InferenceRequest,
    SearchHit,
    SearchRequest,
)

from .clients import InferenceGateway, RetrievalClient
from .telemetry import current_trace_id

_REFUSAL = (
    "I could not find any sources you are entitled to see for that question, so I will not answer."
)


def _build_prompt(question: str, hits: list[SearchHit]) -> str:
    lines = [
        "Answer the question using only the numbered sources below. Cite them inline as [1], [2].",
        "If the sources do not contain the answer, say so plainly.",
        "",
        "Sources:",
    ]
    for i, hit in enumerate(hits, start=1):
        lines.append(f"[{i}] ({hit.doc_id}#chunk{hit.chunk_index}) {hit.content}")
    lines += ["", f"Question: {question}"]
    return "\n".join(lines)


def run_ask(
    req: AskRequest,
    retrieval: RetrievalClient,
    inference: InferenceGateway,
    *,
    task_type: str = "analysis",
) -> AskResponse:
    search = retrieval.search(SearchRequest(query=req.question, roles=req.roles, top_k=5))

    if not search.hits:
        return AskResponse(
            answer=_REFUSAL,
            citations=[],
            trace_id=current_trace_id() or str(uuid.uuid4()),
            grounded=False,
            model_id=None,
        )

    prompt = _build_prompt(req.question, search.hits)
    result = inference.infer(
        InferenceRequest(agent_id=req.agent_id, task_type=task_type, prompt=prompt)
    )
    citations = [Citation(doc_id=h.doc_id, chunk_index=h.chunk_index) for h in search.hits]
    return AskResponse(
        answer=result.content,
        citations=citations,
        trace_id=current_trace_id() or result.trace_id,
        grounded=True,
        model_id=result.model_id,
    )
