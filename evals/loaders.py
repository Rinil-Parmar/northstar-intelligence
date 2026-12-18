"""Load the golden and adversarial eval datasets."""

from __future__ import annotations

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
