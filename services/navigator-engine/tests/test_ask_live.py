"""Optional live end-to-end: the real closed loop across Harbour, Lighthouse, and LiteLLM.

Skipped unless NAVIGATOR_LIVE=1 and all three services are running. Assumes a document has
already been ingested into Harbour for the Risk role. Run:

    # with harbour (8001), lighthouse (8002), and the compose stack all up, and a doc ingested
    NAVIGATOR_LIVE=1 uv run pytest tests/test_ask_live.py -q
"""

from __future__ import annotations

import os

import pytest
from northstar_contracts import AskRequest
from northstar_contracts.identity import acting_as, sign

from navigator_engine.clients import HarbourClient, LighthouseClient
from navigator_engine.pipeline import run_ask

pytestmark = pytest.mark.skipif(
    not os.environ.get("NAVIGATOR_LIVE"), reason="live e2e disabled (set NAVIGATOR_LIVE=1)"
)


def test_live_closed_loop():
    harbour = HarbourClient(os.environ.get("HARBOUR_BASE_URL", "http://localhost:8001"))
    lighthouse = LighthouseClient(os.environ.get("LIGHTHOUSE_BASE_URL", "http://localhost:8002"))

    with acting_as(sign("live-test@northstar.test", ["Risk"])):
        resp = run_ask(
            AskRequest(question="What is the daily wire transfer limit?", roles=["Risk"]),
            harbour,
            lighthouse,
        )
    assert resp.trace_id
    assert isinstance(resp.grounded, bool)
