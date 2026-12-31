"""T-044 step 2: a credit memo from the first draft to the second person's approval."""

from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient
from northstar_contracts import DocumentRead, InferenceResponse, SearchHit, SearchResponse
from test_credit_reviews import RAJ, RIYA, STATEMENT, TERMS, Harbour, Model, _change, _confirm, _get, _read, _step, _who
from test_pages import _decide, _list, _why

from navigator_engine.api import create_app
from navigator_engine.clients import LighthouseError
from navigator_engine.memo_writing import part
from navigator_engine.page_content import plain_text

PROFILE = "The company makes window frames in Sudbury and has 210 employees."
CARL = _who("carl", "Compliance", "Audit")  # can read the sources here, but does not work in lending
BREACH = "Leverage, at most 1.50"


class Library(Harbour):
    documents = {"risk-doc": STATEMENT, "shared-doc": TERMS, "profile-doc": PROFILE}

    def readable(self, doc_ids):
        from northstar_contracts.identity import current_identity

        if "Audit" in current_identity().roles:
            return set(doc_ids)
        return super().readable(doc_ids)

    def search(self, req):
        if len(req.doc_ids) == 1:
            return super().search(req)
        return SearchResponse(
            hits=[SearchHit(doc_id=d, chunk_index=0, content=self.documents[d], score=0) for d in req.doc_ids],
            documents=[DocumentRead(doc_id=d, read=1, total=1) for d in req.doc_ids],
        )


class Writer(Model):
    """Reads the figures like the review tests do, and writes a memo."""

    stopped = False
    meanwhile = None  # something that happens while the AI is writing

    def infer(self, req):
        if req.agent_id != "credit-memo":
            return super().infer(req)
        if self.stopped:
            raise LighthouseError(503, "t", ["kill switch"])
        if self.meanwhile:
            self.meanwhile()
        memo = {
            "business": [{"text": "It makes window frames in Sudbury.", "passages": [3]}],
            "year": [{"text": "It hired 210 people.", "passages": [1]}],  # not what passage 1 says
        }
        if "(profile-doc)" not in req.prompt:
            memo["business"] = []
        return InferenceResponse(
            trace_id="t", model_id="gpt-4o", content=json.dumps(memo), decision="allow", cost_estimate=0
        )


@pytest.fixture
def harbour():
    return Library([])


@pytest.fixture
def model():
    return Writer()


@pytest.fixture
def api(session_factory, harbour, model):
    return TestClient(create_app(retrieval=harbour, inference=model, session_factory=session_factory))


def _draft(api, review_id, who=RIYA, docs=("profile-doc",)):
    return api.post(f"/v1/credit-reviews/{review_id}/memo", json={"doc_ids": list(docs)}, headers=who)


def _page(api, page_id, who=RIYA):
    return api.get(f"/v1/pages/{page_id}", headers=who)


def _memo(api) -> tuple[str, str]:
    """A confirmed review and the page its memo was drafted on."""
    review_id = _read(api)
    _confirm(api, review_id)
    r = _draft(api, review_id)
    assert r.status_code == 200, r.text
    return review_id, r.json()["page_id"]


def _save(api, page_id, body=None, **changes):
    page = _page(api, page_id).json()
    keep = {k: page[k] for k in ("revision", "title", "doc_ids", "team")}
    return api.put(f"/v1/pages/{page_id}", json=keep | {"body": body or page["body"]} | changes, headers=RIYA)


def _fill(api, page_id, heading, text):
    """Type under a heading, in place of what is there."""
    body = _page(api, page_id).json()["body"]
    old = part(body, heading)
    at = next(i for i, n in enumerate(body["content"]) if n is old[0])
    body["content"][at : at + len(old)] = [{"type": "paragraph", "content": [{"type": "text", "text": text}]}]
    r = _save(api, page_id, body)
    assert r.status_code == 200, r.text


def _submit(api, page_id):
    revision = _page(api, page_id).json()["revision"]
    return api.post(f"/v1/pages/{page_id}/submit", json={"revision": revision}, headers=RIYA)


def _submitted(api) -> tuple[str, str]:
    review_id, page_id = _memo(api)
    _fill(api, page_id, BREACH, "The owners add equity.")
    _fill(api, page_id, "Recommendation", "Renew the line.")
    r = _submit(api, page_id)
    assert r.status_code == 200, r.text
    return review_id, page_id


def _approve(api, page_id, who=RAJ, **changes):
    page = _page(api, page_id, who).json()
    shown = {k: page[k] for k in ("revision", "version")}
    return _decide(api, page_id, who, **shown | changes)


def test_from_a_confirmed_review_to_an_approved_memo(api):
    review_id, page_id = _memo(api)
    page = _page(api, page_id).json()
    text = plain_text(page["body"])
    assert page["title"] == "Credit memo: Northern Pine Millwork Ltd., fiscal 2025"
    assert page["doc_ids"] == ["risk-doc", "shared-doc", "profile-doc"]
    assert "Net income was $2,280,000, up 8.1%" in text and "Leverage is 1.54, above the limit of 1.50." in text
    assert page["memo"] == {
        "review_id": review_id, "current": True, "to_write": [BREACH, "Recommendation"],
        "summary_changed": False, "unknown_numbers": [], "extra_docs": ["profile-doc"],
    }  # fmt: skip
    drafted = page["history"][-1]
    assert drafted["event"] == "drafted" and review_id in drafted["note"]
    assert "by gpt-4o: 1 kept, 1 left out" in drafted["note"]
    assert _get(api, review_id).json()["memo"] == {"page_id": page_id, "status": "draft"}
    assert _get(api, review_id, RAJ).json()["memo"] is None  # a draft is its author's alone

    r = _submit(api, page_id)
    assert r.status_code == 422 and BREACH in _why(r) and "Recommendation" in _why(r)
    _fill(api, page_id, BREACH, "The owners add equity.")
    _fill(api, page_id, "Recommendation", "Renew the line.")
    assert _submit(api, page_id).status_code == 200
    assert _get(api, review_id, RAJ).json()["memo"]["status"] == "in_review"
    assert _approve(api, page_id, RIYA).status_code == 403
    assert _approve(api, page_id).status_code == 200
    assert _page(api, page_id, RAJ).json()["status"] == "approved"


# --- Who can draft one, and from what ---


def test_only_the_person_who_confirmed_the_figures_can_draft(api, harbour):
    review_id = _read(api)
    assert _draft(api, review_id).status_code == 409  # not confirmed yet
    _confirm(api, review_id)
    assert _draft(api, review_id, RAJ).status_code == 403
    assert _draft(api, review_id, _who("riya", "Audit")).status_code == 403  # moved out of lending
    assert _draft(api, review_id, docs=["wealth-doc"]).status_code == 422
    assert _draft(api, "nope").status_code == 404


def test_nothing_is_kept_when_the_ai_does_not_answer(api, model, harbour):
    review_id = _read(api)
    _confirm(api, review_id)
    model.stopped = True
    r = _draft(api, review_id)
    assert r.status_code == 503 and "Credit Memo is stopped" in _why(r)
    assert _get(api, review_id).json()["memo"] is None and _list(api, RIYA, "mine")["total"] == 0


def test_two_drafts_at_once_make_one_memo(api):
    review_id = _read(api)
    _confirm(api, review_id)
    with ThreadPoolExecutor(2) as pool:
        codes = {r.status_code for r in pool.map(lambda _: _draft(api, review_id), range(2))}
    assert codes <= {200, 409} and 200 in codes
    assert _list(api, RIYA, "mine")["total"] == 1


# --- The figures under it ---


def _correct(api, review_id):
    """Reopen the review and change a figure, so the memo's figures are old."""
    _step(api, review_id, "reopen", note="Restated")
    _change(api, review_id, "figures", key="total_liabilities", year=2025, action="set", value="19,900,000")
    r = _confirm(api, review_id, note="Restated")
    assert r.status_code == 200, r.text


def test_a_memo_with_old_figures_cannot_be_sent_until_it_is_drafted_again(api):
    review_id, page_id = _memo(api)
    _fill(api, page_id, BREACH, "The owners add equity.")
    _fill(api, page_id, "Recommendation", "Renew the line.")
    _step(api, review_id, "reopen", note="Checking")
    assert not _page(api, page_id).json()["memo"]["current"]
    assert _submit(api, page_id).status_code == 409
    _confirm(api, review_id)  # nothing was changed, so the memo is right again
    assert _page(api, page_id).json()["memo"]["current"]

    _correct(api, review_id)
    r = _submit(api, page_id)
    assert r.status_code == 409 and "draft the memo again" in _why(r)
    assert _draft(api, review_id).json()["page_id"] == page_id
    page = _page(api, page_id).json()
    assert "actual 1.53" in plain_text(page["body"])
    assert page["memo"]["to_write"] == [] and "Renew the line." in plain_text(page["body"])
    assert _submit(api, page_id).status_code == 200


def test_a_memo_with_old_figures_cannot_be_approved(api):
    review_id, page_id = _submitted(api)
    _correct(api, review_id)
    r = _approve(api, page_id)
    assert r.status_code == 409 and "Send it back" in _why(r)
    assert _approve(api, page_id, action="return", note="Old figures").status_code == 200


def test_a_review_that_changes_while_the_ai_writes_stops_the_draft(api, model):
    review_id = _read(api)
    _confirm(api, review_id)
    model.meanwhile = lambda: _step(api, review_id, "reopen", note="Wait")
    assert _draft(api, review_id).status_code == 409
    assert _list(api, RIYA, "mine")["total"] == 0


def test_a_memo_that_is_with_the_reviewer_or_approved_is_not_overwritten(api):
    review_id, page_id = _submitted(api)
    assert "waiting for approval" in _why(_draft(api, review_id))
    _approve(api, page_id)
    assert "new version" in _why(_draft(api, review_id))
    _correct(api, review_id)
    assert not _page(api, page_id).json()["memo"]["current"]  # still approved, and it says it is old

    api.post(f"/v1/pages/{page_id}/new-version", headers=RIYA)
    assert _submit(api, page_id).status_code == 409
    assert _draft(api, review_id).status_code == 200
    assert _submit(api, page_id).status_code == 200
    assert _approve(api, page_id).status_code == 409  # Raj was shown version 1, which is approved already
    revision = _page(api, page_id).json()["revision"]
    assert _decide(api, page_id, RAJ, version=2, revision=revision).status_code == 200


# --- What a person can and cannot do to it ---


def test_someone_outside_lending_can_read_a_memo_but_not_decide(api):
    _, page_id = _submitted(api)
    page = _page(api, page_id, CARL).json()
    assert page["status"] == "in_review" and not page["can_decide"]
    assert _list(api, CARL, "review")["total"] == 0 and _list(api, RAJ, "review")["total"] == 1
    for action in ("approve", "return"):
        assert _approve(api, page_id, CARL, action=action, note="x").status_code == 403


def test_a_memo_keeps_its_documents(api):
    _, page_id = _memo(api)
    r = _save(api, page_id, doc_ids=["shared-doc"])
    assert r.status_code == 422 and "keeps the documents" in _why(r)


def test_changes_by_hand_are_shown_to_the_approver(api):
    _, page_id = _memo(api)
    _fill(api, page_id, BREACH, "The owners add $750,000.")
    _fill(api, page_id, "Recommendation", "Renew the line.")
    body = json.loads(json.dumps(_page(api, page_id).json()["body"]).replace('"$3,100,000"', '"$3,200,000"'))
    assert _save(api, page_id, body).status_code == 200
    _submit(api, page_id)
    memo = _page(api, page_id, RAJ).json()["memo"]
    assert memo["summary_changed"]
    assert {n["number"] for n in memo["unknown_numbers"]} == {"750,000", "3,200,000"}


def test_a_source_number_cannot_name_a_document_the_page_does_not_have(api):
    _, memo_id = _memo(api)
    body = _page(api, memo_id).json()["body"]
    page_id = api.post("/v1/pages", headers=RIYA).json()["id"]
    r = _save(api, page_id, body, title="Copy", doc_ids=["shared-doc"])
    assert r.status_code == 422 and "Add it as a source first" in _why(r)
    assert _save(api, page_id, body, title="Copy", doc_ids=["shared-doc", "risk-doc", "profile-doc"]).status_code == 200
    assert _page(api, page_id).json()["memo"] is None  # a copy is an ordinary page


def test_a_deleted_draft_can_be_drafted_again(api):
    review_id, page_id = _memo(api)
    assert api.delete(f"/v1/pages/{page_id}/draft", headers=RIYA).json() == {"page_deleted": True}
    assert _get(api, review_id).json()["memo"] is None
    assert _draft(api, review_id, docs=()).status_code == 200
    page = _page(api, _get(api, review_id).json()["memo"]["page_id"]).json()
    assert "gave nothing we could use" in plain_text({"type": "doc", "content": part(page["body"], "The business")})
