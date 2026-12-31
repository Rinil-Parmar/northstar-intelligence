"""Harbour's audit log shows tampering too (T-041 Part C). The rules are tested in depth in Lighthouse."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from northstar_contracts.identity import HEADER, sign
from sqlalchemy import text

from harbour_data.api import create_app
from harbour_data.audit import record_audit
from harbour_data.quality import DUPLICATE


@pytest.fixture()
def client(session_factory, settings, fake_embed) -> TestClient:
    return TestClient(create_app(session_factory=session_factory, settings=settings, embed_client=fake_embed))


def test_a_changed_record_is_found(client, session_factory):
    for i in range(3):
        record_audit(session_factory, trace_id=f"t{i}", policy_decision="allow", detail="revealed a SIN")
    assert client.get("/audit/verify").json()["intact"] is True

    with session_factory() as s:
        s.execute(text("ALTER TABLE audit_log DISABLE TRIGGER append_only"))
        s.execute(text("UPDATE audit_log SET detail = 'nothing' WHERE trace_id = 't1'"))
        s.execute(text("ALTER TABLE audit_log ENABLE TRIGGER append_only"))
        s.commit()
    found = client.get("/audit/verify").json()
    assert found["intact"] is False and found["records"] == 1


def test_only_compliance_can_run_the_check(client):
    risk = {HEADER: sign("riya@northstar.test", ["Risk"])}
    assert client.get("/audit/verify", headers=risk).status_code == 403


def test_the_evidence_for_the_regulator_is_counts_only(client, session_factory):
    today = datetime.now(UTC).date().isoformat()
    for decision, detail in (
        ("reveal", "riya unmasked <CA_SIN_1> in 'acme': fraud case"),
        ("reject", "content: empty document"),
        ("reject", DUPLICATE),
    ):
        record_audit(session_factory, trace_id="t", policy_decision=decision, detail=detail)
    r = client.get("/evidence", params={"since": today, "until": today})
    found = {c["label"]: c["count"] for c in r.json()["counts"]}
    assert found["Times someone unmasked private data, with a reason"] == 1
    assert found["Documents refused by the quality checks"] == 1  # the repeat does not count
    assert found["Documents added, private data masked"] == 0  # nor does our note that the log was sealed
    assert r.json()["logs"][0]["intact"] and "acme" not in r.text

    past = client.get("/evidence", params={"since": "2026-01-01", "until": "2026-01-31"}).json()
    assert {c["count"] for c in past["counts"]} == {0}
    risk = {HEADER: sign("riya@northstar.test", ["Risk"])}
    assert client.get("/evidence", params={"since": today, "until": today}, headers=risk).status_code == 403
