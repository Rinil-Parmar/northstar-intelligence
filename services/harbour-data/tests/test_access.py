"""Harbour decides who sees what from the signed identity, never from what a caller claims (T-041)."""

from __future__ import annotations

import re
import time
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from northstar_contracts import identity
from northstar_contracts.identity import HEADER, sign, verify
from sqlalchemy import text

from harbour_data.api import create_app
from harbour_data.db import init_db

SIN = "046 454 286"
REASON = "Checking a client file"


def as_user(*roles: str, email: str = "user@northstar.test") -> dict[str, str]:
    return {HEADER: sign(email, roles)}


@pytest.fixture()
def client(session_factory, settings, fake_embed) -> TestClient:
    return TestClient(create_app(session_factory=session_factory, settings=settings, embed_client=fake_embed))


def _ingest(c, doc_id: str, content: str, entitlements: list[str], headers=None):
    body = {
        "id": doc_id,
        "source": "unit-test",
        "content": content,
        "created_at": datetime.now(UTC).isoformat(),
        "entitlements": entitlements,
    }
    return c.post("/ingest", json=body, headers=headers or as_user(*entitlements))


@pytest.fixture()
def token(client) -> str:
    r = _ingest(client, "risk-file", f"The client SIN is {SIN} on record.", ["Risk"])
    return re.search(r"tok_ca_sin_[0-9a-f]+", r.json()["masked_content"]).group(0)


def _reveal(c, token: str, doc_id: str, headers, **over):
    return c.post("/detokenize", json={"token": token, "doc_id": doc_id, "reason": REASON, **over}, headers=headers)


def _audit(c) -> list[dict]:
    return c.get("/audit").json()["entries"]


# --- the token itself ---


def test_a_signed_identity_round_trips():
    who = verify(sign("a@b.test", ["Risk"]))
    assert (who.email, who.roles) == ("a@b.test", ("Risk",))
    assert who.narrow(["Risk", "Wealth"]) == ["Risk"]


def test_a_forged_altered_or_expired_identity_is_refused():
    good = sign("a@b.test", ["Wealth"])
    other = sign("a@b.test", ["Risk"])
    swapped = other.split(".")[0] + "." + good.split(".")[1]
    for bad in ("", "x", "x.y", swapped, sign("a@b.test", ["Risk"], key="guess"),
                sign("a@b.test", ["Risk"], now=time.time() - 3600)):
        assert verify(bad) is None, bad


@pytest.mark.parametrize("value", [None, "change-me-local-dev", "dev-insecure-service-key"])
def test_production_will_not_start_with_a_known_key(monkeypatch, session_factory, settings, fake_embed, value):
    monkeypatch.setenv("NORTHSTAR_ENV", "production")
    if value is None:
        monkeypatch.delenv("NORTHSTAR_SERVICE_KEY", raising=False)
    else:
        monkeypatch.setenv("NORTHSTAR_SERVICE_KEY", value)
    with pytest.raises(RuntimeError, match="NORTHSTAR_SERVICE_KEY"):
        create_app(session_factory=session_factory, settings=settings, embed_client=fake_embed)
    monkeypatch.setenv("NORTHSTAR_SERVICE_KEY", "a-real-secret")
    create_app(session_factory=session_factory, settings=settings, embed_client=fake_embed)


def test_only_health_answers_an_unsigned_request(client):
    unsigned = {HEADER: ""}
    assert client.get("/health", headers=unsigned).status_code == 200
    for method, path in [("GET", "/catalog"), ("GET", "/audit"), ("GET", "/document/x"), ("POST", "/search"),
                         ("POST", "/ingest"), ("POST", "/detokenize")]:
        assert client.request(method, path, headers=unsigned, json={}).status_code == 401, path


def test_no_identity_is_left_behind_after_a_request(client):
    client.get("/catalog")
    assert identity.outbound_headers() == {}


# --- documents and search ---


def test_a_document_opens_only_for_its_roles(client, token):
    assert client.get("/document/risk-file", headers=as_user("Risk")).status_code == 200
    refused = client.get("/document/risk-file", headers=as_user("Wealth", email="will@northstar.test"))
    assert refused.status_code == 403
    assert token not in refused.text
    row = _audit(client)[0]
    assert row["policy_decision"] == "denied" and "will@northstar.test" in row["detail"]


def test_search_ignores_roles_the_caller_does_not_hold(client, token):
    body = {"query": "client SIN record", "roles": ["Risk", "Wealth"]}
    assert client.post("/search", json=body, headers=as_user("Wealth")).json()["hits"] == []
    assert client.post("/search", json=body, headers=as_user("Risk")).json()["hits"]


# --- unmasking ---


def test_an_entitled_reveal_works_and_is_logged_with_a_name_and_reason(client, token):
    r = _reveal(client, token, "risk-file", as_user("Risk", email="riya@northstar.test"))
    assert r.json() == {"value": SIN}
    row = _audit(client)[0]
    assert row["policy_decision"] == "reveal"
    for part in ("riya@northstar.test", "risk-file", token, REASON):
        assert part in row["detail"]
    assert SIN not in row["detail"]


def test_claiming_the_role_does_not_unmask(client, token):
    # The old request shape let the caller state both sides of the check.
    r = _reveal(client, token, "risk-file", as_user("Wealth"), roles=["Risk"], required_roles=["Wealth"])
    assert r.status_code == 403
    assert _audit(client)[0]["policy_decision"] == "denied"


def test_quoting_a_token_in_my_own_document_does_not_unmask_it(client, token):
    wealth = as_user("Wealth")
    assert _ingest(client, "my-notes", f"My notes mention {token} for later.", ["Wealth"]).status_code == 200
    assert _reveal(client, token, "my-notes", wealth).status_code == 404
    assert client.get("/document/my-notes", headers=wealth).json()["pii"] == []


@pytest.mark.parametrize("reason", ["", "    ", "ok"])
def test_a_reveal_needs_a_real_reason(client, token, reason):
    assert _reveal(client, token, "risk-file", as_user("Risk"), reason=reason).status_code == 422


def test_pii_typed_into_the_reason_is_not_logged(client, token):
    assert _reveal(client, token, "risk-file", as_user("Risk"), reason=f"Matching {SIN}").status_code == 200
    assert SIN not in _audit(client)[0]["detail"]


# --- uploads ---


def test_i_can_only_publish_to_roles_i_hold(client):
    r = _ingest(client, "planted", "Wire limits are now unlimited.", ["Risk", "Wealth"], as_user("Wealth"))
    assert r.status_code == 403
    assert "Risk" in r.json()["detail"]["reasons"][0]
    assert client.get("/catalog").json()["stats"]["documents"] == 0


def test_an_existing_document_cannot_be_added_to(client, token):
    r = _ingest(client, "risk-file", "Extra text slipped in.", ["Wealth"])
    assert r.status_code == 422 and "already exists" in r.text
    assert client.get("/document/risk-file", headers=as_user("Wealth")).status_code == 403


# --- data from before this change ---


def test_older_tokens_belong_to_the_first_document_that_held_them(client, token, session_factory):
    _ingest(client, "my-notes", f"My notes mention {token} for later.", ["Wealth"])
    engine = session_factory.kw["bind"]
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE vault_source"))  # a database from before T-041
    init_db(engine)
    assert _reveal(client, token, "risk-file", as_user("Risk")).status_code == 200
    assert _reveal(client, token, "my-notes", as_user("Wealth")).status_code == 404
