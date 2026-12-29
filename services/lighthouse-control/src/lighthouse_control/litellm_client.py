"""Thin client for the LiteLLM proxy: the only path to a model.

This is injectable so tests can pass a stub and no real model is called.
"""

from __future__ import annotations

from typing import Protocol

import httpx


class InferenceClient(Protocol):
    def complete(self, model: str, prompt: str, metadata: dict | None = None) -> dict: ...


class LiteLLMClient:
    def __init__(self, base_url: str, api_key: str = "", timeout: float = 30.0) -> None:
        self._base = base_url.rstrip("/")
        self._headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        self._timeout = timeout

    def complete(self, model: str, prompt: str, metadata: dict | None = None) -> dict:
        payload: dict = {"model": model, "messages": [{"role": "user", "content": prompt}]}
        if metadata:
            # The proxy forwards this to its logging callbacks (for example Langfuse), so the model
            # call is tied to the same trace_id as the rest of the pillars.
            payload["metadata"] = metadata
        with httpx.Client(timeout=self._timeout) as client:
            resp = client.post(f"{self._base}/chat/completions", json=payload, headers=self._headers)
            resp.raise_for_status()
            data = resp.json()
        usage = data.get("usage", {})
        return {
            "content": data["choices"][0]["message"]["content"],
            "model": data.get("model", model),
            "tokens": usage.get("total_tokens", 0),
            "prompt_tokens": usage.get("prompt_tokens", 0),
            "completion_tokens": usage.get("completion_tokens", 0),
        }
