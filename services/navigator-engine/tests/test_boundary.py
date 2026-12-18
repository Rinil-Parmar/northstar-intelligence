"""Enforces the hard pillar boundary: Navigator never calls an LLM SDK or a pillar's internals."""

from __future__ import annotations

import pathlib

_SRC = pathlib.Path(__file__).resolve().parents[1] / "src" / "navigator_engine"
_FORBIDDEN = (
    "import openai",
    "from openai",
    "import anthropic",
    "from anthropic",
    "import litellm",
    "from litellm",
    "harbour_data",
    "lighthouse_control",
)


def test_navigator_never_imports_llm_sdk_or_pillar_internals():
    offenders = []
    for py in _SRC.rglob("*.py"):
        text = py.read_text(encoding="utf-8")
        for bad in _FORBIDDEN:
            if bad in text:
                offenders.append(f"{py.name}: {bad}")
    assert not offenders, offenders
