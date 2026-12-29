"""Lighthouse takes the caller's name and role from the signed identity, never from the body (T-041)."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from northstar_contracts.identity import HEADER, sign

from lighthouse_control.api import create_app

STOP = {"action": "trip", "reason": "drill"}


@pytest.fixture()
def client(session_factory, redis_client, settings) -> TestClient:
    return TestClient(
        create_app(
            redis_client=redis_client, session_factory=session_factory, litellm=object(), settings=settings
        )
    )


def test_unsigned_requests_are_refused(client):
    unsigned = {HEADER: ""}
    assert client.get("/health", headers=unsigned).status_code == 200
    for method, path in [("POST", "/v1/inference"), ("POST", "/v1/inference/stream"), ("GET", "/v1/audit"),
                         ("GET", "/v1/metrics"), ("POST", "/v1/killswitch/a"), ("PATCH", "/v1/guardrails/injection")]:
        assert client.request(method, path, headers=unsigned, json={}).status_code == 401, path


def test_only_compliance_can_change_a_control(client):
    risk = {HEADER: sign("riya@northstar.test", ["Risk"])}
    assert client.post("/v1/killswitch/agent-1", json=STOP, headers=risk).status_code == 403
    assert client.patch("/v1/guardrails/injection", json={"enabled": False}, headers=risk).status_code == 403
    assert client.get("/v1/killswitch/agent-1").json()["tripped"] is False
    guards = {g["key"]: g["enabled"] for g in client.get("/v1/guardrails").json()["guardrails"]}
    assert guards["injection"] is True


def test_the_audit_names_the_signed_user_not_the_claimed_one(client):
    claimed = {"actor": "somebody.else@northstar.test"}
    state = client.post("/v1/killswitch/agent-1", json={**STOP, **claimed}).json()
    assert state["changed_by"] == "compliance@northstar.test"
    client.patch("/v1/guardrails/injection", json={"enabled": False, "note": "drill", **claimed})
    rows = str(client.get("/v1/audit").json()["entries"])
    assert "compliance@northstar.test" in rows and "somebody.else" not in rows
