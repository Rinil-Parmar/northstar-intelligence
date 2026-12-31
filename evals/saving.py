"""Sends a test result to Lighthouse, which keeps it as evidence for OSFI E-23. Add --save to an eval to use it.

Lighthouse takes results only from someone signed in with the Evals role, and no user has that role. The result
carries the commit it was measured on, and says so when there were changes that are not committed.
LIGHTHOUSE_URL picks the service.
"""

from __future__ import annotations

import os
import subprocess
import sys

import httpx

from retrieval import _as

LIGHTHOUSE_URL = os.getenv("LIGHTHOUSE_URL", "http://127.0.0.1:8002").rstrip("/")


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], capture_output=True, text=True, check=True).stdout.strip()


def code_version() -> str:
    changed = _git("status", "--porcelain", "--untracked-files=no")
    return _git("rev-parse", "--short", "HEAD") + (" with changes not committed" if changed else "")


def save(target: str, name: str, passed: bool, bar: str, scores: dict[str, str]) -> None:
    """`bar` says what it takes to pass, because a score means little without it. Does nothing without --save, so
    trying something out never becomes evidence."""
    if "--save" not in sys.argv:
        return
    body = {
        "target": target,
        "name": name,
        "passed": passed,
        "scores": [{"label": label, "value": value} for label, value in ({"To pass": bar} | scores).items()],
        "code_version": code_version(),
    }
    r = httpx.post(f"{LIGHTHOUSE_URL}/v1/tests", json=body, headers=_as(["Evals"]), timeout=30.0)
    r.raise_for_status()
    print(f"\nSaved in Lighthouse as evidence for {target}.")
