"""Which name each AI worker uses at Lighthouse. The stop switch works by name, so the server sets it and
a caller can never pick another one to get past a stop."""

from __future__ import annotations

import pytest
from _fakes import FakeRetrieval
from fastapi.testclient import TestClient
from northstar_contracts.identity import HEADER, sign

from navigator_engine.api import create_app

ALICE = {HEADER: sign("alice@northstar.test", ["Compliance", "Risk"])}


class RecordingInference:
    def __init__(self, response) -> None:
        self.response = response
        self.agent_ids: list[str] = []

    def infer(self, req):
        self.agent_ids.append(req.agent_id)
        return self.response


@pytest.fixture
def setup(session_factory, sample_hits, agent_response):
    inference = RecordingInference(agent_response)
    app = create_app(
        retrieval=FakeRetrieval(sample_hits), inference=inference, session_factory=session_factory
    )
    return TestClient(app), inference


@pytest.mark.parametrize("key", ["policy-expense", "credit-risk"])
def test_each_agent_runs_under_its_own_name(setup, key):
    client, inference = setup
    body = {"roles": ["Risk"], "agent_id": "someone-else", "inputs": {"question": "Is this allowed?"}}
    r = client.post(f"/v1/agents/{key}/run", json=body, headers=ALICE)
    assert r.status_code == 200, r.text
    assert inference.agent_ids == [key]


def test_a_notebook_question_runs_as_the_notebook_assistant(setup):
    client, inference = setup
    nb = client.post("/v1/notebooks", json={}, headers=ALICE).json()
    body = {"question": "What is the limit?", "roles": ["Risk"], "agent_id": "someone-else"}
    r = client.post(f"/v1/notebooks/{nb['id']}/ask", json=body, headers=ALICE)
    assert r.status_code == 200, r.text
    assert inference.agent_ids == ["notebook-assistant"]


def test_a_direct_question_runs_as_the_notebook_assistant(setup):
    client, inference = setup
    body = {"question": "What is the limit?", "roles": ["Risk"], "agent_id": "someone-else"}
    r = client.post("/v1/ask", json=body)
    assert r.status_code == 200, r.text
    assert inference.agent_ids == ["notebook-assistant"]
