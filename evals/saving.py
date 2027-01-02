"""Sends a test result to Lighthouse, which keeps it as evidence for OSFI E-23. Add --save to an eval to use it.

Lighthouse takes results only from someone signed in with the Evals role, and no user has that role. The result
carries the commit it was measured on, and says so when there were changes that are not committed.
LIGHTHOUSE_URL picks the service. EVIDENCE_URL picks another one to keep the result in: the evals put made-up
documents in Harbour, so we run them on a test copy and keep only the results in the real Lighthouse. The result
says so.
"""

from __future__ import annotations

import os
import subprocess
import sys

import httpx

from retrieval import _as

LIGHTHOUSE_URL = os.getenv("LIGHTHOUSE_URL", "http://127.0.0.1:8002").rstrip("/")
EVIDENCE_URL = os.getenv("EVIDENCE_URL", LIGHTHOUSE_URL).rstrip("/")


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
    where = {} if EVIDENCE_URL == LIGHTHOUSE_URL else {"Measured on": "A test copy with the same code"}
    body = {
        "target": target,
        "name": name,
        "passed": passed,
        "scores": [{"label": label, "value": value} for label, value in ({"To pass": bar} | scores | where).items()],
        "code_version": code_version(),
    }
    r = httpx.post(f"{EVIDENCE_URL}/v1/tests", json=body, headers=_as(["Evals"]), timeout=30.0)
    r.raise_for_status()
    print(f"\nSaved in Lighthouse as evidence for {target}.")
