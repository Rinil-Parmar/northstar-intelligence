"""The closed loop: retrieve (Harbour) -> ground -> infer (Lighthouse) -> cited answer.

Governance baked in: retrieval is RBAC-filtered by Harbour, and if the caller is entitled to
no sources we refuse without ever calling a model (no data, no answer).
"""

from __future__ import annotations

import re
import uuid
from collections.abc import Iterator, Sequence
from dataclasses import dataclass

from northstar_contracts import (
    AskRequest,
    AskResponse,
    Citation,
    InferenceDelta,
    InferenceRequest,
    SearchHit,
    SearchRequest,
    SearchResponse,
)

from .clients import InferenceGateway, RetrievalClient
from .telemetry import current_trace_id

_REFUSAL = (
    "I could not find any sources you are entitled to see for that question, so I will not answer."
)
_NONE_LEFT = (
    "None of the documents chosen for this notebook are available to you any more. "
    "Choose others, or search all your documents."
)

_TOP_K = 5
_NEIGHBOURS = 1  # passages read on each side of a match
_WHOLE_UP_TO = 40  # chosen documents of up to about 2,400 words together are read from start to end

# How much of the conversation goes along with a question.
_TURNS = 3
_ANSWER_CHARS = 1200

# Inline citation markers the prompt asks for: [1], [2], or [1, 2].
_CITE = re.compile(r"\[(\d+(?:\s*,\s*\d+)*)\]")

# How the prompt asks the model to say that something is missing.
NOT_FOUND = "Not in your documents:"

# Phrases where the model honestly says the sources do not answer the question. Such an answer is safe
# (no hallucination) but it is NOT grounded, so it must not wear the Grounded badge.
_UNSUPPORTED = re.compile(
    r"do(?:es)? not contain|not contained in|no information|could ?n[o'’]t find|not found in|"
    r"not in (?:your|the|these|any) (?:document|source|passage)s?\b|"
    r"do(?:es)? not have|do ?n[o'’]t have|not mentioned|not specified|not stated|unable to find|"
    r"no relevant|do(?:es)? not (?:mention|specify|state|provide|include|say|cover)",
    re.IGNORECASE,
)
# The same words can be a fact ("staff do not have to file a receipt [2]"), so with a citation they only
# count as missing when the sentence is about the sources.
_ABOUT_SOURCES = re.compile(r"\b(?:source|document|passage|excerpt|text|information)s?\b", re.IGNORECASE)

_SENTENCE = re.compile(r"(?<=[.!?\]])\s+|\n+")
_LATE_CITE = re.compile(r"([.!?])\s*((?:\[[\d, ]+\])+)")  # "a fact. [1]" belongs to the fact


@dataclass(frozen=True)
class Turn:
    """An earlier question in the same notebook, and its answer."""

    question: str
    answer: str


def _assess(answer: str, hits: list[SearchHit]) -> tuple[bool, bool, list[Citation]]:
    """(grounded, partial, citations), judged from the answer itself and not from what was retrieved.

    Grounded: it cites passages and leaves nothing out. Partial: it cites passages and also says something
    is missing. Citations are the passages it used, under the numbers its text gives them.
    """
    cited: set[int] = set()
    missing = False
    for sentence in _SENTENCE.split(_LATE_CITE.sub(r" \2\1", answer)):
        numbers = {int(n) for group in _CITE.findall(sentence) for n in group.split(",")}
        numbers = {n for n in numbers if 1 <= n <= len(hits)}
        says_missing = NOT_FOUND.lower() in sentence.lower() or (
            _UNSUPPORTED.search(sentence) and (not numbers or _ABOUT_SOURCES.search(sentence))
        )
        if says_missing:
            missing = True
        else:
            cited |= numbers
    citations = [
        Citation(doc_id=hits[n - 1].doc_id, chunk_index=hits[n - 1].chunk_index, number=n) for n in sorted(cited)
    ]
    return bool(cited) and not missing, bool(cited) and missing, citations


def _build_prompt(
    question: str, hits: list[SearchHit], previous: Sequence[Turn] = (), instructions: str = ""
) -> str:
    lines = [
        "Answer the question using only the numbered passages below.",
        "- After each fact, give the number of the passage it comes from, like [1] or [2][5].",
        "- The answer may be spread over several passages. Read them all and give the whole answer, with its "
        "conditions, limits and exceptions.",
        "- When two documents give different rules or numbers for the same thing, do not choose between them. "
        "Say that they disagree and give what each document says, with its number.",
        "- Start with the direct answer. Use plain words, and a short bulleted list for several points.",
        "- Answer what was asked and then stop. Do not remark on details, exceptions or conditions that the "
        "passages happen to leave out.",
        f'- Only when the question itself asks for something the passages do not give, end with one line that '
        f'starts with "{NOT_FOUND}" and names that part of the question. If they answer none of the '
        "question, reply with only that line.",
    ]
    if previous:
        lines += [
            "",
            "Earlier in this conversation. Use it only to understand what the question refers to, never as a "
            'source of facts. A short question like "What about X?" asks the last question again, about X:',
        ]
        for turn in previous:
            answer = re.sub(rf"\s*{_CITE.pattern}", "", turn.answer)  # those numbers meant other passages
            if len(answer) > _ANSWER_CHARS:
                answer = answer[:_ANSWER_CHARS] + "..."
            lines += [f"User: {turn.question}", f"Assistant: {answer}"]
    lines += ["", "Passages:"]
    doc_id = None
    for i, hit in enumerate(hits, start=1):
        if hit.doc_id != doc_id:
            doc_id = hit.doc_id
            lines.append(f"Document {doc_id}:")
        lines.append(f"[{i}] {hit.content}")
    # Lighthouse finds the question by looking for it from the end, so it stays last. The reminder is here because
    # the cheap model left out duties that depend on something, and next to the question it works best (ADR-011).
    lines += [
        "",
        "Before you answer, go through every passage and note each rule that belongs to the question, also the ones "
        "that apply only in some cases. Leave none out.",
        *(["", instructions] if instructions else []),
        "",
        f"Question: {question}",
    ]
    return "\n".join(lines)


def _retrieve(req: AskRequest, retrieval: RetrievalClient, previous: Sequence[Turn]) -> SearchResponse:
    return retrieval.search(
        SearchRequest(
            query=req.question,
            roles=req.roles,
            top_k=_TOP_K,
            doc_ids=req.doc_ids,
            context=" ".join(t.question for t in previous[-2:])[-2000:] or None,
            neighbours=_NEIGHBOURS,
            whole_up_to=_WHOLE_UP_TO,
        )
    )


def _refuse(found: SearchResponse) -> AskResponse:
    return AskResponse(
        answer=_NONE_LEFT if found.unavailable else _REFUSAL,
        citations=[],
        trace_id=current_trace_id() or str(uuid.uuid4()),
        grounded=False,
        model_id=None,
        unavailable=found.unavailable,
    )


def _answered(answer: str, trace_id: str, model_id: str, found: SearchResponse) -> AskResponse:
    grounded, partial, citations = _assess(answer, found.hits)
    return AskResponse(
        answer=answer,
        citations=citations,
        trace_id=current_trace_id() or trace_id,
        grounded=grounded,
        partial=partial,
        model_id=model_id,
        documents=found.documents,
        unavailable=found.unavailable,
    )


def run_ask(
    req: AskRequest,
    retrieval: RetrievalClient,
    inference: InferenceGateway,
    *,
    task_type: str = "analysis",
    previous: Sequence[Turn] = (),
    instructions: str = "",
) -> AskResponse:
    """`instructions` go just before the question. They come from our code, never from a user."""
    previous = previous[-_TURNS:]
    found = _retrieve(req, retrieval, previous)
    if not found.hits:
        return _refuse(found)
    prompt = _build_prompt(req.question, found.hits, previous, instructions)
    result = inference.infer(
        InferenceRequest(
            agent_id=req.agent_id, task_type=task_type, prompt=prompt, question=req.question
        )
    )
    return _answered(result.content, result.trace_id, result.model_id, found)


@dataclass
class Reading:
    """The search is done and the model is about to read this many passages."""

    passages: int
    documents: int


def stream_ask(
    req: AskRequest,
    retrieval: RetrievalClient,
    inference: InferenceGateway,
    *,
    task_type: str = "analysis",
    previous: Sequence[Turn] = (),
) -> Iterator[Reading | str | AskResponse]:
    """run_ask, but yielding how far it is, the answer's text as Lighthouse releases it, then the AskResponse.

    Grounding needs the full answer, so it is only judged at the end.
    """
    previous = previous[-_TURNS:]
    found = _retrieve(req, retrieval, previous)
    if not found.hits:
        yield _refuse(found)
        return
    yield Reading(len(found.hits), len({h.doc_id for h in found.hits}))

    prompt = _build_prompt(req.question, found.hits, previous)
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
            yield _answered(answer, event.trace_id, event.model_id, found)
