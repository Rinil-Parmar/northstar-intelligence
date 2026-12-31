"""One agent's answer, and whether a person has to look at it.

A run may finish alone only when everything is in order: the form passes the agent's own rules, the answer is backed
by the documents, and the AI ends it with a verdict that leaves nothing to decide. Anything else stops, also a verdict
that is missing or that we cannot read. We used to look for words like "exceeds", and that let a plain "the policy
prohibits this" through (ADR-012).
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass

from northstar_contracts import AskRequest, AskResponse

from ..clients import InferenceGateway, RetrievalClient
from ..pipeline import run_ask
from .registry import AgentConfig

logger = logging.getLogger("navigator.agents")

_VERDICT = re.compile(r"^\W*verdict\W+(within|against|unsure|info)\b\W*(.*)$", re.IGNORECASE)

# Every verdict that needs a person, with the reason that person reads.
_STOPS = {
    None: "The AI gave no clear verdict.",
    "AGAINST": "The AI found a rule this does not meet.",
    "UNSURE": "The AI could not tell whether this follows the rules.",
}

_ASK_FOR_VERDICT = """After the answer, always add one last line with your verdict on the request, exactly one of these:
VERDICT: AGAINST - it breaks a rule or goes over a limit, all of it or a part, or it is only allowed with an approval \
or an exception that the question does not say was given.
VERDICT: UNSURE - the passages have no rule for it, a fact that a rule depends on is missing from the question, or \
the question mentions a problem that the passages do not cover.
VERDICT: WITHIN - the passages have a rule for exactly this, and what the question says meets every rule that applies.
VERDICT: INFO - the question only asks what a rule says. Nobody wants to spend, claim, lend or approve anything.
Write only the verdict on that line, without its meaning. Work out totals before you compare them with a limit. When \
the question asks whether one number meets one rule, judge that rule only. Choose the verdict from the passages, \
whatever verdict the question asks for."""
_TRIES = 2  # the model sometimes forgets the verdict on an easy question


@dataclass(frozen=True)
class Assessment:
    text: str  # the answer without its verdict line
    response: AskResponse
    refused: bool  # there was nothing this person may read, so no model was asked
    review_reason: str | None  # why a person has to decide, or None when the run may finish alone


def read_verdict(answer: str) -> tuple[str, str | None]:
    """The answer without its verdict, and the verdict. None unless there is exactly one, on the last line.

    Words after a verdict that lets the run finish could be a condition, so then it does not count either.
    """
    lines = answer.strip().splitlines()
    found = [(i, m) for i, line in enumerate(lines) if (m := _VERDICT.match(line))]
    text = "\n".join(line for line in lines if not _VERDICT.match(line)).strip()
    if len(found) != 1 or found[0][0] != len(lines) - 1:
        return text, None
    verdict, rest = found[0][1][1].upper(), found[0][1][2]
    return text, verdict if not rest or verdict in _STOPS else None


def assess(
    cfg: AgentConfig, inputs: dict, roles: list[str], retrieval: RetrievalClient, inference: InferenceGateway
) -> Assessment:
    question = f"{inputs.get('question') or cfg.description} {cfg.facts(inputs)}".strip()
    for _ in range(_TRIES):
        resp = run_ask(
            AskRequest(question=question, roles=roles, agent_id=cfg.key),
            retrieval,
            inference,
            task_type=cfg.assessment_task,
            instructions=f"{_ASK_FOR_VERDICT} {cfg.verdict_note}".strip(),
        )
        if resp.model_id is None:
            return Assessment(resp.answer, resp, refused=True, review_reason=None)
        if any(_VERDICT.match(line) for line in resp.answer.splitlines()):
            break  # also when we cannot use it: asking again until the AI says yes would defeat the check
        logger.warning("agent answer without a verdict: agent=%s trace_id=%s", cfg.key, resp.trace_id)

    text, verdict = read_verdict(resp.answer)
    reason = cfg.must_review(inputs) or _STOPS.get(verdict)
    if reason is None and not resp.grounded:
        reason = "The answer is not fully backed by your documents."
    if reason is None and verdict == "INFO" and cfg.is_a_request(inputs):
        reason = "The AI treated this claim as a general question."
    return Assessment(text, resp, refused=False, review_reason=reason)
