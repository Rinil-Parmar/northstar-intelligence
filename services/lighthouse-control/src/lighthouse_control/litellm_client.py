"""Thin client for the LiteLLM proxy: the only path to a model.

This is injectable so tests can pass a stub and no real model is called.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Iterator
from typing import Protocol

import httpx


class InferenceClient(Protocol):
    def complete(self, model: str, prompt: str, metadata: dict | None = None) -> dict: ...

    def stream(self, model: str, prompt: str, metadata: dict | None = None) -> Iterator[dict]: ...


class ModelStreamError(Exception):
    """The model's stream reported an error, or ended before it was finished."""


def _lines(chunks: Iterable[str]) -> Iterator[str]:
    # Not httpx's iter_lines: that also splits on characters such as U+2028, which can sit inside the JSON.
    held = ""
    for chunk in chunks:
        *lines, held = (held + chunk).split("\n")
        yield from lines
    yield held


def _usage(usage: dict) -> dict:
    return {
        "tokens": usage.get("total_tokens", 0),
        "prompt_tokens": usage.get("prompt_tokens", 0),
        "completion_tokens": usage.get("completion_tokens", 0),
    }


class LiteLLMClient:
    def __init__(
        self,
        base_url: str,
        api_key: str = "",
        timeout: float = 30.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._base = base_url.rstrip("/")
        self._headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        self._timeout = timeout
        self._transport = transport

    def _payload(self, model: str, prompt: str, metadata: dict | None) -> dict:
        payload: dict = {"model": model, "messages": [{"role": "user", "content": prompt}]}
        if metadata:
            # The proxy forwards this to its logging callbacks (for example Langfuse), so the model
            # call is tied to the same trace_id as the rest of the pillars.
            payload["metadata"] = metadata
        return payload

    def complete(self, model: str, prompt: str, metadata: dict | None = None) -> dict:
        payload = self._payload(model, prompt, metadata)
        with httpx.Client(timeout=self._timeout, transport=self._transport) as client:
            resp = client.post(f"{self._base}/chat/completions", json=payload, headers=self._headers)
            resp.raise_for_status()
            data = resp.json()
        return {
            "content": data["choices"][0]["message"]["content"],
            "model": data.get("model", model),
            **_usage(data.get("usage", {})),
        }

    def stream(self, model: str, prompt: str, metadata: dict | None = None) -> Iterator[dict]:
        """Yield {"content": text} as the model writes, then its token usage once at the end."""
        payload = self._payload(model, prompt, metadata)
        payload |= {"stream": True, "stream_options": {"include_usage": True}}
        with (
            httpx.Client(timeout=self._timeout, transport=self._transport) as client,
            client.stream(
                "POST", f"{self._base}/chat/completions", json=payload, headers=self._headers
            ) as resp,
        ):
            resp.raise_for_status()
            for line in _lines(resp.iter_text()):
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    return
                chunk = json.loads(data)
                if "error" in chunk:
                    raise ModelStreamError(str(chunk["error"]))
                for choice in chunk.get("choices") or []:
                    if text := (choice.get("delta") or {}).get("content"):
                        yield {"content": text}
                if chunk.get("usage"):
                    yield _usage(chunk["usage"])
        raise ModelStreamError("the model's stream ended early")
