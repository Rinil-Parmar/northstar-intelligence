"""T-010: pages. Who can open one, who can sign it off, and proof of what was signed off."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import pytest
from _fakes import FakeInference, FakeRetrieval
from fastapi.testclient import TestClient
from northstar_contracts.identity import HEADER, sign
from sqlalchemy import text

from navigator_engine.api import create_app
from navigator_engine.page_content import BadContent, clean, plain_text, private_data


def _who(name: str, *roles: str) -> dict[str, str]:
    return {HEADER: sign(f"{name}@northstar.test", roles)}


RIYA = _who("riya", "Risk")
RAJ = _who("raj", "Risk")
WILL = _who("will", "Wealth")
AVNI = _who("avni", "Risk", "Wealth", "Compliance")


def _doc(*paragraphs: str) -> dict:
    return {
        "type": "doc",
        "content": [{"type": "paragraph", "content": [{"type": "text", "text": p}]} for p in paragraphs],
    }


@pytest.fixture
def harbour():
    return FakeRetrieval([])


@pytest.fixture
def api(session_factory, harbour):
    return TestClient(create_app(retrieval=harbour, inference=FakeInference(), session_factory=session_factory))


def _save(api, page_id, who=RIYA, revision=1, **changes):
    body = {"revision": revision, "title": "Loan limits", "body": _doc("Loans stop at ten percent."), "team": []}
    return api.put(f"/v1/pages/{page_id}", json=body | {"doc_ids": ["risk-doc"]} | changes, headers=who)


def _draft(api, who=RIYA, **changes) -> str:
    page_id = api.post("/v1/pages", headers=who).json()["id"]
    r = _save(api, page_id, who, **changes)
    assert r.status_code == 200, r.text
    return page_id


def _submitted(api, who=RIYA, **changes) -> str:
    page_id = _draft(api, who, **changes)
    r = api.post(f"/v1/pages/{page_id}/submit", json={"revision": 2}, headers=who)
    assert r.status_code == 200, r.text
    return page_id


def _decide(api, page_id, who=RAJ, action="approve", **changes):
    body = {"action": action, "version": 1, "revision": 2} | changes
    return api.post(f"/v1/pages/{page_id}/decide", json=body, headers=who)


def _get(api, page_id, who, version=None):
    return api.get(f"/v1/pages/{page_id}", params={"version": version} if version else {}, headers=who)


def _list(api, who, view, **params) -> dict:
    return api.get("/v1/pages", params={"view": view, **params}, headers=who).json()


def _why(r) -> str:
    return r.json()["detail"]["reasons"][0]


# --- From draft to approved ---


def test_a_page_goes_from_draft_to_approved(api):
    page_id = _submitted(api)
    assert [p["id"] for p in _list(api, RAJ, "review")["pages"]] == [page_id]
    assert _get(api, page_id, RAJ).json()["can_decide"]
    assert _decide(api, page_id).status_code == 200

    page = _get(api, page_id, RAJ).json()
    assert (page["status"], page["decided_by"], page["can_decide"]) == ("approved", "raj@northstar.test", False)
    assert [(e["event"], e["actor"].split("@")[0]) for e in page["history"]] == [
        ("created", "riya"),
        ("submitted", "riya"),
        ("approved", "raj"),
    ]
    assert _list(api, RAJ, "review")["total"] == 0
    assert _list(api, RAJ, "approved")["total"] == 1


def test_nobody_approves_their_own_page(api):
    page_id = _submitted(api)
    r = _decide(api, page_id, RIYA)
    assert r.status_code == 403
    assert not _get(api, page_id, RIYA).json()["can_decide"]
    assert _list(api, RIYA, "review")["total"] == 0


def test_a_returned_page_needs_a_reason_and_goes_back_to_its_author(api):
    page_id = _submitted(api)
    assert _decide(api, page_id, action="return").status_code == 422
    assert _decide(api, page_id, action="return", note="Name the exceptions.").status_code == 200
    assert _get(api, page_id, RAJ).status_code == 404  # a draft again, so the author's alone
    page = _get(api, page_id, RIYA).json()
    assert (page["status"], page["note"]) == ("draft", "Name the exceptions.")
    assert _list(api, RIYA, "mine")["pages"][0]["returned"]


def test_only_a_draft_can_be_edited(api):
    page_id = _submitted(api)
    assert _save(api, page_id, revision=2).status_code == 409
    _decide(api, page_id)
    assert _save(api, page_id, revision=2).status_code == 409


def test_an_approved_page_stays_in_place_while_a_new_version_is_written(api):
    page_id = _submitted(api)
    _decide(api, page_id)
    assert api.post(f"/v1/pages/{page_id}/new-version", headers=RIYA).status_code == 200
    assert api.post(f"/v1/pages/{page_id}/new-version", headers=RIYA).status_code == 409
    assert _save(api, page_id, body=_doc("Loans stop at twelve percent.")).status_code == 200

    seen = _get(api, page_id, RAJ).json()
    assert seen["version"] == 1 and "ten percent" in str(seen["body"])
    assert _get(api, page_id, RAJ, 2).status_code == 404
    api.post(f"/v1/pages/{page_id}/submit", json={"revision": 2}, headers=RIYA)
    assert _decide(api, page_id, version=2).status_code == 200
    assert "twelve percent" in str(_get(api, page_id, RAJ).json()["body"])
    assert "ten percent" in str(_get(api, page_id, RAJ, 1).json()["body"])
    assert _list(api, RAJ, "approved")["total"] == 1


# --- The sign-off belongs to one exact text ---


def test_a_decision_on_text_that_has_changed_since_is_refused(api):
    page_id = _submitted(api)
    api.post(f"/v1/pages/{page_id}/withdraw", headers=RIYA)
    _save(api, page_id, revision=2, body=_doc("Loans have no limit."))
    api.post(f"/v1/pages/{page_id}/submit", json={"revision": 3}, headers=RIYA)
    assert _decide(api, page_id, revision=2).status_code == 409
    assert _get(api, page_id, RIYA).json()["status"] == "in_review"


def test_two_reviewers_at_once_make_one_decision(api):
    page_id = _submitted(api)
    with ThreadPoolExecutor(2) as pool:
        codes = sorted(r.status_code for r in pool.map(lambda w: _decide(api, page_id, w), [RAJ, AVNI]))
    assert codes == [200, 409]


def test_a_second_tab_cannot_overwrite_the_first(api):
    page_id = _draft(api)
    assert _save(api, page_id, revision=1, body=_doc("Old tab.")).status_code == 409
    assert "ten percent" in str(_get(api, page_id, RIYA).json()["body"])


def test_sending_the_same_save_twice_is_not_a_conflict(api):
    page_id = _draft(api)
    again = _save(api, page_id, revision=1)
    assert (again.status_code, again.json()["revision"]) == (200, 2)


# --- Who can open it ---


def test_a_page_is_as_closed_as_its_sources(api):
    page_id = _submitted(api, AVNI, doc_ids=["risk-doc", "wealth-doc"])
    for one_role in (RIYA, WILL):
        assert _get(api, page_id, one_role).status_code == 404
        assert _decide(api, page_id, one_role).status_code == 404
        assert _list(api, one_role, "review")["total"] == 0
    assert _get(api, page_id, _who("both", "Risk", "Wealth")).status_code == 200


def test_the_author_is_locked_out_too_when_their_access_ends(api):
    page_id = _draft(api)
    moved = _who("riya", "Wealth")
    r = _get(api, page_id, moved)
    assert r.status_code == 403 and "no longer have access" in _why(r)
    assert api.post(f"/v1/pages/{page_id}/submit", json={"revision": 2}, headers=moved).status_code == 403
    assert _list(api, moved, "mine")["total"] == 1  # still theirs to delete
    assert api.delete(f"/v1/pages/{page_id}/draft", headers=moved).status_code == 200


def test_a_page_without_sources_is_for_the_teams_its_author_picked(api):
    page_id = _submitted(api, AVNI, doc_ids=[], team=["Wealth"])
    assert _get(api, page_id, WILL).status_code == 200
    assert _get(api, page_id, RIYA).status_code == 404
    assert _list(api, WILL, "review")["total"] == 1
    assert _list(api, RIYA, "review")["total"] == 0


def test_an_author_cannot_reach_past_their_own_access(api):
    page_id = _draft(api)
    assert _save(api, page_id, revision=2, doc_ids=["wealth-doc"]).status_code == 422
    assert _save(api, page_id, revision=2, doc_ids=[], team=["Wealth"]).status_code == 422


def test_drafts_and_other_peoples_steps_stay_private(api):
    page_id = _draft(api)
    assert _get(api, page_id, RAJ).status_code == 404
    assert _save(api, page_id, RAJ, revision=2).status_code == 404
    for step in ("submit", "withdraw", "new-version"):
        assert api.post(f"/v1/pages/{page_id}/{step}", json={"revision": 2}, headers=RAJ).status_code == 404
    assert api.delete(f"/v1/pages/{page_id}/draft", headers=RAJ).status_code == 404


def test_nothing_opens_when_harbour_cannot_be_asked(api, harbour):
    page_id = _submitted(api)
    harbour.down = True
    assert _get(api, page_id, RAJ).status_code == 502
    assert _decide(api, page_id).status_code == 502
    assert api.get("/v1/pages", params={"view": "review"}, headers=RAJ).status_code == 502
    assert _list(api, RIYA, "mine")["total"] == 1


def test_a_draft_still_saves_while_harbour_is_down(api, harbour):
    page_id = _draft(api)
    harbour.down = True
    assert _save(api, page_id, revision=2, body=_doc("More words.")).status_code == 200


# --- What a page may hold ---


def test_private_data_is_pointed_out_and_stops_a_review(api):
    page_id = _draft(api)
    saved = _save(api, page_id, revision=2, body=_doc("The client's SIN is 046 454 286.")).json()
    assert saved["private"] == ["a SIN"]
    r = api.post(f"/v1/pages/{page_id}/submit", json={"revision": 3}, headers=RIYA)
    assert r.status_code == 422 and "a SIN" in _why(r) and "046" not in r.text


def test_a_number_split_by_formatting_is_still_found():
    parts = [{"type": "text", "text": "046 4"}, {"type": "text", "text": "54 286", "marks": [{"type": "bold"}]}]
    body = clean({"type": "doc", "content": [{"type": "paragraph", "content": parts}]})
    assert private_data("Notes", body) == ["a SIN"]
    assert private_data("Notes", _doc("Call 416-555-0143 or write to help@bank.test.")) == []


@pytest.mark.parametrize(
    ("changes", "says"),
    [({"title": ""}, "title"), ({"body": _doc("  ")}, "empty"), ({"doc_ids": []}, "which teams")],
)
def test_an_unfinished_page_is_not_sent_for_review(api, changes, says):
    page_id = _draft(api, **changes)
    r = api.post(f"/v1/pages/{page_id}/submit", json={"revision": 2}, headers=RIYA)
    assert r.status_code == 422 and says in _why(r)


@pytest.mark.parametrize(
    "bad",
    [
        {"type": "image", "attrs": {"src": "https://evil.test/pixel.gif"}},
        {"type": "script", "content": [{"type": "text", "text": "alert(1)"}]},
        {"type": "text", "text": "x", "marks": [{"type": "link", "attrs": {"href": "javascript:alert(1)"}}]},
        {"type": "text", "text": "x", "marks": [{"type": "link", "attrs": {"href": "https://a.test/\nb"}}]},
        {"type": "text", "text": "x", "marks": [{"type": "highlight"}]},
        {"type": "text", "text": "\x00"},
        "text",
    ],
)
def test_content_that_is_not_on_the_list_is_refused(bad):
    with pytest.raises(BadContent):
        clean({"type": "doc", "content": [bad]})


def test_only_known_attributes_are_kept():
    heading = {"type": "heading", "attrs": {"level": 2, "onclick": "x"}, "content": [{"type": "text", "text": "A"}]}
    link = {"type": "link", "attrs": {"href": "https://a.test", "target": "_top"}}
    text_ = {"type": "text", "text": "B", "marks": [link]}
    body = clean({"type": "doc", "content": [heading, {"type": "paragraph", "content": [text_]}]})
    assert body["content"][0]["attrs"] == {"level": 2}
    assert body["content"][1]["content"][0]["marks"] == [{"type": "link", "attrs": {"href": "https://a.test"}}]
    assert plain_text(body) == "A\nB"


def test_content_that_is_far_too_deep_or_long_is_refused():
    deep: dict = {"type": "paragraph"}
    for _ in range(60):
        deep = {"type": "blockquote", "content": [deep]}
    for body in ({"type": "doc", "content": [deep]}, _doc("x" * 300_001)):
        with pytest.raises(BadContent):
            clean(body)


# --- Deleting, lists and the log ---


def test_deleting_a_draft_keeps_the_approved_version_and_the_record(api, session_factory):
    page_id = _submitted(api)
    assert api.delete(f"/v1/pages/{page_id}/draft", headers=RIYA).status_code == 409
    _decide(api, page_id)
    api.post(f"/v1/pages/{page_id}/new-version", headers=RIYA)
    assert api.delete(f"/v1/pages/{page_id}/draft", headers=RIYA).json() == {"page_deleted": False}
    assert _get(api, page_id, RIYA).json()["status"] == "approved"

    other = _draft(api)
    assert api.delete(f"/v1/pages/{other}/draft", headers=RIYA).json() == {"page_deleted": True}
    assert _get(api, other, RIYA).status_code == 404
    with session_factory() as s:
        kept = s.scalars(text("select event from nav_page_log where page_id = :p order by id"), {"p": other})
        assert list(kept) == ["created", "discarded"]


def test_lists_are_paged_and_searched(api):
    for i in range(3):
        _draft(api, title=f"Policy {i}")
    assert [p["title"] for p in _list(api, RIYA, "mine", limit=2)["pages"]] == ["Policy 2", "Policy 1"]
    assert [p["title"] for p in _list(api, RIYA, "mine", limit=2, offset=2)["pages"]] == ["Policy 0"]
    assert _list(api, RIYA, "mine", limit=2)["total"] == 3
    assert [p["title"] for p in _list(api, RIYA, "mine", q="policy 1")["pages"]] == ["Policy 1"]


def test_the_log_shows_when_an_approved_page_was_changed_in_the_database(api, session_factory):
    page_id = _submitted(api)
    _decide(api, page_id)
    assert api.get("/v1/pages/log/verify", headers=RIYA).status_code == 403
    assert api.get("/v1/pages/log/verify", headers=AVNI).json()["intact"]

    with session_factory() as s:
        s.execute(text("update nav_page_version set title = 'No limits' where page_id = :p"), {"p": page_id})
        s.commit()
    found = api.get("/v1/pages/log/verify", headers=AVNI).json()
    assert not found["intact"] and "not the text that was approved" in found["problem"]
    for who in (RIYA, RAJ):  # and nobody gets to read it as if it was approved
        r = _get(api, page_id, who)
        assert r.status_code == 409 and "does not match" in _why(r)

    with session_factory() as s:
        s.execute(text("delete from nav_page_version where page_id = :p"), {"p": page_id})
        s.commit()
    assert "is gone" in api.get("/v1/pages/log/verify", headers=AVNI).json()["problem"]


def test_the_page_log_cannot_be_edited(api, session_factory):
    _draft(api)
    with session_factory() as s, pytest.raises(Exception, match="cannot be changed"):
        s.execute(text("update nav_page_log set actor = 'someone else'"))
