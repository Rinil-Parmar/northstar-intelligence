"""Streaming an answer without ever showing text the output guardrails have not seen.

The model writes a few characters at a time, but a rule can only judge whole words and numbers. So I hold
the text back until a sentence (or a list line) is complete, scan it, and only then release it.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Generator, Iterable, Iterator

import anyio
from fastapi.responses import StreamingResponse
from starlette.concurrency import run_in_threadpool

from .guardrails import GuardrailResult

# Where it is safe to release: after sentence punctuation and a space, or at a line end. A line that ends
# in a digit or a dash is held, because the PII patterns allow a line break inside a number.
_BOUNDARY = re.compile(r"[.!?][\"'*)\]]*\s+|[^\s\d-][ \t]*\n\s*")


class OutputBlocked(Exception):
    def __init__(self, reasons: list[str]) -> None:
        super().__init__("; ".join(reasons))
        self.reasons = reasons


def release_checked(pieces: Iterable[str], scan: Callable[[str], GuardrailResult]) -> Iterator[str]:
    """Yield the text a sentence at a time, each only after it passes. Raises OutputBlocked otherwise.

    Each scan covers everything written so far, not just the new sentence, so the verdict is the same one
    the whole answer would get.
    """
    released, held = "", ""

    def check(text: str) -> str:
        result = scan(released + text)
        if result.decision == "block":
            raise OutputBlocked(result.reasons)
        return text

    for piece in pieces:
        held += piece
        cut = max((m.end() for m in _BOUNDARY.finditer(held)), default=0)
        if cut:
            ready, held = check(held[:cut]), held[cut:]
            released += ready
            yield ready
    if held:
        yield check(held)


def sse(event: dict) -> str:
    # json.dumps escapes every line separator, so one event is always one line.
    return f"data: {json.dumps(event)}\n\n"


class EventStream(StreamingResponse):
    """Server-sent events that close their generator as soon as the reader leaves.

    Starlette only stops iterating on a disconnect. Closing it here is what stops the model and records
    the usage, instead of leaving both to garbage collection.
    """

    media_type = "text/event-stream"

    def __init__(self, events: Generator[str]) -> None:
        super().__init__(events, headers={"cache-control": "no-cache, no-transform"})
        self._events = events

    async def __call__(self, scope, receive, send) -> None:
        try:
            await super().__call__(scope, receive, send)
        finally:
            with anyio.CancelScope(shield=True):
                await run_in_threadpool(self._events.close)
