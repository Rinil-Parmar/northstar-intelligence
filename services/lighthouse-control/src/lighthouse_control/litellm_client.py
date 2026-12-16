"""Thin client for the LiteLLM proxy: the only path to a model.

This is injectable so tests can pass a stub and no real model is called.
"""

from __future__ import annotations

from typing import Protocol

import httpx


class InferenceClient(Protocol):
    def complete(self, model: str, prompt: str) -> dict: ...


class LiteLLMClient:
    def __init__(self, base_url: str, api_key: str = "", timeout: float = 30.0) -> None:
        self._base = base_url.rstrip("/")
        self._headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        self._timeout = timeout

    def complete(self, model: str, prompt: str) -> dict:
        payload = {"model": model, "messages": [{"role": "user", "content": prompt}]}
        with httpx.Client(timeout=self._timeout) as client:
            resp = client.post(f"{self._base}/chat/completions", json=payload, headers=self._headers)
            resp.raise_for_status()
            data = resp.json()
        usage = data.get("usage", {})
        return {
            "content": data["choices"][0]["message"]["content"],
            "model": data.get("model", model),
            "tokens": usage.get("total_tokens", 0),
        }
