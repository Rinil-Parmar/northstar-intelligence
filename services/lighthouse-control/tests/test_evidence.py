"""The OSFI E-23 evidence: reviews by two people, saved test results, gaps that show, and a file that proves itself."""

from __future__ import annotations

import hashlib
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta

import httpx
import pytest
from _people import SECOND, approve
from fastapi.testclient import TestClient
from northstar_contracts.evidence import EvidenceCount, LogCheck, PillarEvidence, whole_days
from northstar_contracts.identity import HEADER, acting_as, sign
from sqlalchemy import text

from lighthouse_control import cards
from lighthouse_control.api import create_app
from lighthouse_control.audit import record_audit
from lighthouse_control.pillars import HttpPillars
from lighthouse_control.registry import register_model

TODAY = datetime.now(UTC).date()
RISK = {HEADER: sign("riya@northstar.test", ["Risk"])}
RUNNER = {HEADER: sign("eval@northstar.test", ["Evals"])}
PERIOD = {"since": (TODAY - timedelta(days=30)).isoformat(), "until": TODAY.isoformat()}


class FakePillars:
    def __init__(self) -> None:
        self.harbour: PillarEvidence | None = PillarEvidence(
            logs=[LogCheck(name="Data access log", intact=True, records=12)],
            counts=[EvidenceCount(label="Documents added", count=3)],
        )

    def evidence(self, since: date, until: date):
        return {"Harbour": self.harbour, "Navigator": PillarEvidence(logs=[], counts=[])}


@pytest.fixture()
def pillars() -> FakePillars:
    return FakePillars()


@pytest.fixture()
def client(session_factory, redis_client, settings, pillars) -> TestClient:
    return TestClient(
        create_app(
            redis_client=redis_client, session_factory=session_factory, litellm=object(), settings=settings,
            pillars=pillars,
        )
    )  # fmt: skip


def _review(client, target="credit-review", days=300, **change):
    body = {
        "target": target,
        "result": "fit_with_limits",
        "findings": "Checked 24 reviews against the documents.",
        "next_review": (TODAY + timedelta(days=days)).isoformat(),
    }
    return client.post("/v1/reviews", json=body | change)


def _test(client, headers=RUNNER, **change):
    body = {
        "target": "credit-review",
        "name": "Figures and limits",
        "passed": True,
        "scores": [{"label": "right", "value": "131 of 131"}],
        "code_version": "abc1234",
    }
    return client.post("/v1/tests", json=body | change, headers=headers)


def _evidence(client, **period):
    r = client.get("/v1/evidence", params=PERIOD | period)
    assert r.status_code == 200, r.text
    return r.json()


def _item(client, name="credit-review"):
    return next(i for i in _evidence(client)["items"] if i["id"] == name)


def _gaps(client, about="credit-review") -> str:
    return " ".join(g["text"] for g in _evidence(client)["gaps"] if g["about"] == about)


def _why(r) -> str:
    return r.json()["detail"]["reasons"][0]


# --- the registry ---


def test_every_model_and_agent_we_run_has_a_card(client):
    items = _evidence(client)["items"]
    assert {i["id"] for i in items} == {name for name, card in cards.CARDS.items() if not card.retired_on}
    for i in items:
        missing = [f for f in ("developer", "origin", "depends_on", "data_sources", "approved_uses", "limitations")
                   if not i[f]]  # fmt: skip
        assert not missing, (i["id"], missing)


def test_what_we_do_not_know_is_a_gap(client):
    assert "its exact version" in _gaps(client, "gpt-6-luna")
    assert "exact version" not in _gaps(client, "credit-review")


def test_a_model_or_agent_that_nobody_registered_is_a_gap(client, session_factory):
    record_audit(session_factory, trace_id="t", agent_id="mystery", policy_decision="allow", model_id="gpt-9")
    assert "not in the registry" in _gaps(client, "mystery") and "not in the registry" in _gaps(client, "gpt-9")


def test_a_model_we_stopped_using_is_listed_as_retired(client, session_factory):
    register_model(session_factory, "gpt-4o", "lighthouse-platform", 2, "The old model")  # from before T-048
    evidence = _evidence(client)
    assert "gpt-4o" in {r["id"] for r in evidence["retired"]}
    assert not _gaps(client, "gpt-4o") and "gpt-4o" not in {i["id"] for i in evidence["items"]}
    assert "gpt-4o" not in {m["model_id"] for m in client.get("/v1/registry").json()["models"]}


# --- reviews ---


def test_a_review_counts_only_after_a_second_person_approves_it(client):
    assert "Nobody has signed off" in _gaps(client)
    asked = _review(client)
    assert asked.status_code == 202 and asked.json()["change"]["kind"] == "review"
    assert _item(client)["review"] is None and "waiting for a second person" in _gaps(client)
    own = client.post(f"/v1/changes/{asked.json()['change']['id']}/decide", json={"action": "approve"})
    assert own.status_code == 403

    assert approve(client, asked).status_code == 200
    review = _item(client)["review"]
    assert (review["state"], review["result"]) == ("current", "fit_with_limits")
    assert (review["reviewed_by"], review["approved_by"]) == ("compliance@northstar.test", "second@northstar.test")
    assert "signed off" not in _gaps(client)


def test_a_change_to_the_agent_makes_its_review_outdated(client, monkeypatch):
    approve(client, _review(client))
    monkeypatch.setitem(cards.CARDS, "credit-review", replace(cards.CARDS["credit-review"], version="next"))
    assert _item(client)["review"]["state"] == "outdated"
    assert "changed after it was signed off" in _gaps(client)


def test_a_review_of_an_older_description_cannot_be_approved(client, monkeypatch):
    asked = _review(client)
    monkeypatch.setitem(cards.CARDS, "credit-review", replace(cards.CARDS["credit-review"], version="next"))
    r = approve(client, asked)
    assert r.status_code == 409 and "Review it again" in _why(r)


@pytest.mark.parametrize("change", [
    """UPDATE control_change SET details = jsonb_set(details::jsonb, '{result}', '"fit"')::json""",
    """UPDATE control_change SET details = jsonb_set(details::jsonb, '{next_review}', '"2099-01-01"')::json""",
    "UPDATE control_change SET decided_by = 'someone@northstar.test'",
    "UPDATE control_change SET reason = 'All perfect.'",
])  # fmt: skip
def test_a_review_changed_in_the_database_does_not_count(client, session_factory, change):
    approve(client, _review(client))
    with session_factory() as s:
        s.execute(text(change))
        s.commit()
    assert _item(client)["review"]["state"] == "altered" and "does not count" in _gaps(client)


def test_a_late_review_and_an_unfit_agent_are_gaps(client, monkeypatch):
    approve(client, _review(client, days=10, result="not_fit"))
    assert "not fit for use, and it is not stopped" in _gaps(client)

    class Later(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime.now(tz) + timedelta(days=11)

    monkeypatch.setattr("lighthouse_control.evidence.datetime", Later)
    assert "next review was due" in _gaps(client)
    client.post("/v1/killswitch/credit-review", json={"action": "trip", "reason": "not fit"})
    assert "not stopped" not in _gaps(client)


@pytest.mark.parametrize(("change", "status", "why"), [
    ({"days": 0}, 422, "next review"),
    ({"days": 366}, 422, "within 365 days"),  # the highest risk tier: once a year
    ({"target": "navigator-ui"}, 404, "not in use"),
    ({"target": "nothing"}, 404, "not in use"),
])  # fmt: skip
def test_a_review_has_to_make_sense(client, change, status, why):
    r = _review(client, **change)
    assert r.status_code == status and why in _why(r)
    assert _review(client, findings="  ").status_code == 422


def test_a_lower_risk_model_may_wait_longer(client):
    assert _review(client, "text-embedding-3-small", days=1000).status_code == 202


# --- test results ---


def test_a_saved_result_is_shown_and_the_last_run_counts(client):
    assert "No test result" in _gaps(client)
    assert _test(client, passed=False).status_code == 201
    assert "did not pass" in _gaps(client)
    _test(client)
    [shown] = _item(client)["tests"]
    assert shown["passed"] and shown["scores"] == [{"label": "right", "value": "131 of 131"}]
    assert shown["code_version"] == "abc1234" and "test" not in _gaps(client).lower()


def test_nobody_can_type_in_a_score(client):
    assert _test(client, headers=SECOND).status_code == 403
    assert _test(client, target="nothing").status_code == 404


def test_a_score_changed_in_the_database_does_not_count(client, session_factory):
    _test(client, passed=False)
    with session_factory() as s:
        s.execute(text("UPDATE model_test SET passed = true"))
        s.commit()
    assert "does not count" in _gaps(client)


# --- the evidence ---


def test_only_compliance_sees_it(client):
    assert client.get("/v1/evidence", params=PERIOD, headers=RISK).status_code == 403
    assert client.post("/v1/evidence/file", json=PERIOD, headers=RISK).status_code == 403
    assert client.get(f"/v1/evidence/file/{'0' * 64}", headers=RISK).status_code == 403
    assert client.post("/v1/reviews", json={}, headers=RISK).status_code in (403, 422)


def test_use_is_counted_for_the_period(client, session_factory):
    for decision in ("allow", "allow", "block"):
        record_audit(
            session_factory, trace_id="t", agent_id="credit-review", model_id="gpt-6-luna", policy_decision=decision,
            cost_usd=0.5,
        )  # fmt: skip
    assert _item(client)["use"] == {"requests": 3, "stopped": 1, "cost_usd": 1.5}
    assert _item(client, "gpt-6-luna")["use"]["requests"] == 3
    assert _item(client)["not_counted"] is None
    assert "not counted" in _item(client, "text-embedding-3-small")["not_counted"]
    before = _evidence(client, since="2025-01-01", until="2025-01-31")
    assert all(i["use"]["requests"] == 0 for i in before["items"]) and before["changes"] == []


@pytest.mark.parametrize(("since", "until"), [
    (TODAY, TODAY - timedelta(days=1)),
    (TODAY, TODAY + timedelta(days=1)),
    (TODAY - timedelta(days=800), TODAY),
])  # fmt: skip
def test_the_period_has_to_make_sense(client, since, until):
    r = client.get("/v1/evidence", params={"since": since.isoformat(), "until": until.isoformat()})
    assert r.status_code == 422 and "Pick" in _why(r)


def test_the_last_day_is_included():
    start, end = whole_days(date(2026, 12, 1), date(2026, 12, 31))
    assert start == datetime(2026, 12, 1, tzinfo=UTC) and end == datetime(2027, 1, 1, tzinfo=UTC)


def test_the_other_services_are_in_it_and_a_silent_one_is_a_gap(client, pillars):
    found = _evidence(client)
    assert [x["name"] for x in found["logs"]] == ["Activity log", "Data access log"]
    assert found["counts"] == [{"label": "Documents added", "count": 3}]
    pillars.harbour = None
    assert "did not answer" in _gaps(client, "Harbour")


def test_a_broken_log_is_a_gap(client, session_factory, pillars):
    pillars.harbour.logs[0] = LogCheck(name="Data access log", intact=False, records=4, problem="Record 5 was changed.")
    assert "Record 5 was changed." in _gaps(client, "Data access log")


def test_the_file_proves_itself_and_shows_an_edit(client):
    client.post("/v1/killswitch/credit-risk", json={"action": "trip", "reason": "<script>alert(1)</script>"})
    r = client.post("/v1/evidence/file", json=PERIOD)
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"]
    mark = r.headers["x-evidence-fingerprint"]
    assert mark == hashlib.sha256(r.content).hexdigest()
    assert "<script" not in r.text and "&lt;script&gt;" in r.text
    assert r.text.index("What is missing") < r.text.index("<h2>Models and agents")

    known = client.get(f"/v1/evidence/file/{mark}").json()
    assert known["known"] and "compliance@northstar.test" in known["what"]
    edited = hashlib.sha256(r.content.replace(b"Nobody has", b"Somebody has")).hexdigest()
    assert client.get(f"/v1/evidence/file/{edited}").json() == {"known": False}


def test_a_fingerprint_typed_into_a_reason_is_not_a_file(client):
    fake = "a" * 64
    client.post("/v1/killswitch/credit-risk", json={"action": "trip", "reason": f"x, fingerprint {fake}"})
    assert client.get(f"/v1/evidence/file/{fake}").json() == {"known": False}


# --- asking the other services ---


def test_the_other_services_are_asked_as_the_signed_in_person(monkeypatch):
    seen = []

    def answer(request: httpx.Request) -> httpx.Response:
        seen.append((request.url.path, request.url.params["until"], request.headers[HEADER]))
        if request.url.path == "/evidence":
            return httpx.Response(200, json={"logs": [], "counts": []})
        return httpx.Response(200, json={"something": "else"})

    pillars = HttpPillars("http://harbour", "http://navigator")
    pillars._http = httpx.Client(transport=httpx.MockTransport(answer))
    token = sign("compliance@northstar.test", ["Compliance"])
    with acting_as(token):
        found = pillars.evidence(date(2026, 12, 1), date(2026, 12, 31))
    assert found == {"Harbour": PillarEvidence(logs=[], counts=[]), "Navigator": None}
    assert sorted(seen) == [("/evidence", "2026-12-31", token), ("/v1/evidence", "2026-12-31", token)]
