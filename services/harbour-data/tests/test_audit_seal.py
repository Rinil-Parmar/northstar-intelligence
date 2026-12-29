"""Harbour's audit log shows tampering too (T-041 Part C). The rules are tested in depth in Lighthouse."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from northstar_contracts.identity import HEADER, sign
from sqlalchemy import text

from harbour_data.api import create_app
from harbour_data.audit import record_audit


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
