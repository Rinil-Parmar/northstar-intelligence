"""The closed loop: retrieve (Harbour) -> ground -> infer (Lighthouse) -> cited answer.

Governance baked in: retrieval is RBAC-filtered by Harbour, and if the caller is entitled to
no sources we refuse without ever calling a model (no data, no answer).
"""

from __future__ import annotations

import re
import uuid
from collections.abc import Iterator
from dataclasses import dataclass

from northstar_contracts import (
    AskRequest,
    AskResponse,
    Citation,
    InferenceDelta,
    InferenceRequest,
    SearchHit,
    SearchRequest,
)

from .clients import InferenceGateway, RetrievalClient
from .telemetry import current_trace_id

_REFUSAL = (
    "I could not find any sources you are entitled to see for that question, so I will not answer."
)

# Inline citation markers the prompt asks for, e.g. [1], [2].
_CITE = re.compile(r"\[(\d+)\]")

# Phrases where the model honestly says the sources do not answer the question. Such an answer is safe
# (no hallucination) but it is NOT grounded, so it must not wear the Grounded badge.
_UNSUPPORTED = re.compile(
    r"do(?:es)? not contain|not contained in|no information|could ?n[o']t find|not found in|"
    r"do(?:es)? not have|do ?n[o']t have|not mentioned|not specified|not stated|unable to find|"
    r"no relevant",
    re.IGNORECASE,
)


def _assess_grounding(answer: str, hits: list[SearchHit]) -> tuple[bool, list[Citation]]:
    """Grounded only if the answer cites at least one retrieved source and does not declare the
    sources insufficient. Citations are the sources the answer actually referenced, not every hit."""
    indices = sorted({int(n) for n in _CITE.findall(answer) if 1 <= int(n) <= len(hits)})
    cited = [Citation(doc_id=hits[i - 1].doc_id, chunk_index=hits[i - 1].chunk_index) for i in indices]
    grounded = bool(cited) and _UNSUPPORTED.search(answer) is None
    return grounded, (cited if grounded else [])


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


def _refuse() -> AskResponse:
    return AskResponse(
        answer=_REFUSAL,
        citations=[],
        trace_id=current_trace_id() or str(uuid.uuid4()),
        grounded=False,
        model_id=None,
    )


def run_ask(
    req: AskRequest,
    retrieval: RetrievalClient,
    inference: InferenceGateway,
    *,
    task_type: str = "analysis",
) -> AskResponse:
    search = retrieval.search(SearchRequest(query=req.question, roles=req.roles, top_k=5))

    if not search.hits:
        return _refuse()

    prompt = _build_prompt(req.question, search.hits)
    result = inference.infer(
        InferenceRequest(
            agent_id=req.agent_id, task_type=task_type, prompt=prompt, question=req.question
        )
    )
    grounded, citations = _assess_grounding(result.content, search.hits)
    return AskResponse(
        answer=result.content,
        citations=citations,
        trace_id=current_trace_id() or result.trace_id,
        grounded=grounded,
        model_id=result.model_id,
    )


@dataclass
class Reading:
    """The search is done and the model is about to read this many passages."""

    passages: int


def stream_ask(
    req: AskRequest,
    retrieval: RetrievalClient,
    inference: InferenceGateway,
    *,
    task_type: str = "analysis",
) -> Iterator[Reading | str | AskResponse]:
    """run_ask, but yielding how far it is, the answer's text as Lighthouse releases it, then the AskResponse.

    Grounding needs the full answer, so it is only judged at the end.
    """
    search = retrieval.search(SearchRequest(query=req.question, roles=req.roles, top_k=5))
    if not search.hits:
        yield _refuse()
        return
    yield Reading(len(search.hits))

    prompt = _build_prompt(req.question, search.hits)
    answer = ""
    for event in inference.stream(
        InferenceRequest(
            agent_id=req.agent_id, task_type=task_type, prompt=prompt, question=req.question
        )
    ):
        if isinstance(event, InferenceDelta):
            answer += event.text
            yield event.text
        else:
            grounded, citations = _assess_grounding(answer, search.hits)
            yield AskResponse(
                answer=answer,
                citations=citations,
                trace_id=current_trace_id() or event.trace_id,
                grounded=grounded,
                model_id=event.model_id,
            )
