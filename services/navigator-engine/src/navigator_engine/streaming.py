"""Server-sent events to the web tier."""

from __future__ import annotations

import json
from collections.abc import Generator

import anyio
from fastapi.responses import StreamingResponse
from starlette.concurrency import run_in_threadpool


def sse(event: dict) -> str:
    # json.dumps escapes every line separator, so one event is always one line.
    return f"data: {json.dumps(event)}\n\n"


class EventStream(StreamingResponse):
    """Server-sent events that close their generator as soon as the reader leaves.

    Starlette only stops iterating on a disconnect. Closing it here is what saves the text so far and
    hangs up on Lighthouse, instead of leaving both to garbage collection.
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
