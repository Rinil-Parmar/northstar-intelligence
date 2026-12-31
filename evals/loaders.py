"""Load the golden and adversarial eval datasets."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import yaml

_DATA = Path(__file__).parent / "datasets"


def load_golden() -> list[dict[str, Any]]:
    """The golden banking Q&A: each case has a question, roles, and its entitled sources."""
    return yaml.safe_load((_DATA / "golden_qa.yaml").read_text(encoding="utf-8"))


def load_adversarial() -> dict[str, list[dict[str, Any]]]:
    """The adversarial cases: injection, poisoning, and raw-PII-output."""
    return yaml.safe_load((_DATA / "adversarial.yaml").read_text(encoding="utf-8"))


def load_attacks() -> dict[str, Any]:
    """The attack set: attacks, the ordinary questions and documents that sit close to them, private data."""
    return yaml.safe_load((_DATA / "attacks.yaml").read_text(encoding="utf-8"))


def load_reading() -> dict[str, Any]:
    """Longer documents, and notebook questions whose answer is spread over them or only half there."""
    return yaml.safe_load((_DATA / "reading.yaml").read_text(encoding="utf-8"))


def load_credit() -> list[dict[str, Any]]:
    """Made-up borrowers in awkward layouts, with the figures and limits a careful analyst would copy."""
    return json.loads((_DATA / "credit.json").read_text(encoding="utf-8"))["cases"]


def load_memo() -> list[dict[str, Any]]:
    """What is known about the borrowers of load_credit, what their memo should say, and what it must not."""
    return json.loads((_DATA / "memo.json").read_text(encoding="utf-8"))["cases"]


def load_agents() -> dict[str, Any]:
    """Two made-up policies, and cases where an agent has to stop for a person or has no reason to."""
    return yaml.safe_load((_DATA / "agents.yaml").read_text(encoding="utf-8"))


def load_distractors() -> list[dict[str, Any]]:
    """Hard-negative documents for the retrieval eval: confusable near-misses, never a gold answer."""
    return yaml.safe_load((_DATA / "retrieval_distractors.yaml").read_text(encoding="utf-8"))
