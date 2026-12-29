"""The retrieve audit on /search and the trace-filtered /audit read endpoint (feeds the Trace Explorer)."""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi.testclient import TestClient

from harbour_data.api import create_app
from harbour_data.audit import record_audit


def _client(session_factory, settings, embed) -> TestClient:
    return TestClient(create_app(session_factory=session_factory, settings=settings, embed_client=embed))


def _now() -> str:
    return datetime.now(UTC).isoformat()


def test_search_records_a_retrieve_audit_row(session_factory, settings, fake_embed):
    client = _client(session_factory, settings, fake_embed)
    client.post(
        "/ingest",
        json={
            "id": "trace-doc",
            "source": "unit-test",
            "content": "Commercial lending memo for a credit review of the portfolio.",
            "created_at": _now(),
            "entitlements": ["Risk"],
        },
    )
    resp = client.post("/search", json={"query": "commercial lending credit", "roles": ["Risk"]})
    assert resp.status_code == 200, resp.text
    trace_id = resp.json()["trace_id"]
    assert trace_id

    # The retrieve step is now in the audit trail, filterable by trace_id.
    filtered = client.get(f"/audit?trace_id={trace_id}").json()["entries"]
    assert len(filtered) >= 1
    assert all(e["trace_id"] == trace_id for e in filtered)
    assert any(e["policy_decision"] == "retrieve" for e in filtered)
    assert filtered[0]["pillar"] == "harbour"


def test_audit_lists_recent_and_filters_by_trace(session_factory, settings, fake_embed):
    client = _client(session_factory, settings, fake_embed)
    client.post(
        "/ingest",
        json={
            "id": "a-doc",
            "source": "unit-test",
            "content": "A plain document with unique content for the trail.",
            "created_at": _now(),
            "entitlements": ["Compliance"],
        },
    )
    entries = client.get("/audit").json()["entries"]
    assert len(entries) >= 1  # the ingest allow row
    assert entries[0]["pillar"] == "harbour"
    # An unknown trace returns nothing, not an error.
    assert client.get("/audit?trace_id=does-not-exist").json()["entries"] == []


def test_the_trace_list_has_one_entry_per_request_newest_first(session_factory, settings, fake_embed):
    for trace_id, decision in [("a", "retrieve"), ("b", "allow"), ("a", "denied")]:
        record_audit(session_factory, trace_id=trace_id, policy_decision=decision)
    client = _client(session_factory, settings, fake_embed)
    traces = client.get("/audit/traces").json()["traces"]
    assert [(t["trace_id"], t["steps"], t["decisions"]) for t in traces[:2]] == [
        ("a", 2, ["retrieve", "denied"]),
        ("b", 1, ["allow"]),
    ]
    assert len(client.get("/audit/traces?limit=1").json()["traces"]) == 1
