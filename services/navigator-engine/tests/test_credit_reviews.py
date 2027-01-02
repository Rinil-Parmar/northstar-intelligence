"""T-044: a credit review from the first reading to a locked, provable result."""

from __future__ import annotations

import json

import httpx
import pytest
from _fakes import FakeRetrieval
from fastapi.testclient import TestClient
from northstar_contracts import DocumentRead, InferenceResponse, SearchHit, SearchResponse
from northstar_contracts.identity import HEADER, sign
from sqlalchemy import text

from navigator_engine.api import create_app
from navigator_engine.clients import LighthouseError

STATEMENT = (
    "Year ended December 31. In thousands of dollars. 2025 2024 Interest expense 900 870 Amortization 1,500 1,450 "
    "Income before income taxes 3,100 2,870 Income tax 820 760 Net income 2,280 2,110 Total assets 33,000 31,020 "
    "Total liabilities 20,000 19,900 Shareholders' equity 13,000 11,120 Repayment of long-term debt 1,600 1,500"
)
LINES = [
    ("interest_expense", "900", "870"),
    ("depreciation_amortization", "1,500", "1,450"),
    ("income_before_tax", "3,100", "2,870"),
    ("income_tax", "820", "760"),
    ("net_income", "2,280", "2,110"),
    ("total_assets", "33,000", "31,020"),
    ("total_liabilities", "20,000", "19,900"),
    ("shareholders_equity", "13,000", "11,120"),
    ("principal_repaid", "1,600", "1,500"),
]
TERMS = "Debt service coverage of at least 1.25. Total liabilities to equity of at most 1.50. No dividends over 500."


def _who(name: str, *roles: str) -> dict[str, str]:
    return {HEADER: sign(f"{name}@northstar.test", roles)}


RIYA = _who("riya", "Risk")
RAJ = _who("raj", "Risk")
WILL = _who("will", "Wealth")
AVNI = _who("avni", "Risk", "Wealth", "Compliance")


class Harbour(FakeRetrieval):
    documents = {"risk-doc": STATEMENT, "shared-doc": TERMS}
    total = 1

    def search(self, req):
        if self.down:
            raise httpx.ConnectError("harbour is down")
        doc = req.doc_ids[0]
        return SearchResponse(
            hits=[SearchHit(doc_id=doc, chunk_index=0, content=self.documents[doc], score=0)],
            documents=[DocumentRead(doc_id=doc, read=1, total=self.total)],
        )


class Model:
    def __init__(self) -> None:
        self.error: Exception | None = None
        self.unit = "thousands"
        self.figures = [
            {"key": key, "year": year, "printed": printed, "passage": 1}
            for key, *both in LINES
            for year, printed in zip((2025, 2024), both, strict=True)
        ]
        self.limits = [
            {"metric": "dscr", "name": "DSCR", "kind": "min", "printed": "1.25", "passage": 1},
            {"metric": "debt_to_equity", "name": "Leverage", "kind": "max", "printed": "1.50", "passage": 1},
            {"metric": "other", "name": "Dividends", "kind": "max", "printed": "500", "passage": 1},
        ]

    def infer(self, req):
        if self.error:
            raise self.error
        answer = {"limits": self.limits} if "limits" in req.question else {"unit": self.unit, "figures": self.figures}
        content = json.dumps(answer)
        return InferenceResponse(trace_id="t", model_id="gpt-4o", content=content, decision="allow", cost_estimate=0)


@pytest.fixture
def harbour():
    return Harbour([])


@pytest.fixture
def model():
    return Model()


@pytest.fixture
def api(session_factory, harbour, model):
    return TestClient(create_app(retrieval=harbour, inference=model, session_factory=session_factory))


def _start(api, who=RIYA, **changes):
    body = {"borrower": "Northern Pine Millwork Ltd.", "statement_docs": ["risk-doc"], "terms_docs": ["shared-doc"]}
    return api.post("/v1/credit-reviews", json=body | changes, headers=who)


def _read(api, who=RIYA, **changes) -> str:
    review_id = _start(api, who, **changes).json()["id"]
    r = _step(api, review_id, "read")
    assert r.status_code == 200, r.text
    return review_id


def _step(api, review_id, step, who=RIYA, **body):
    return api.post(f"/v1/credit-reviews/{review_id}/{step}", json=body, headers=who)


def _get(api, review_id, who=RIYA):
    return api.get(f"/v1/credit-reviews/{review_id}", headers=who)


def _change(api, review_id, what, who=RIYA, **body):
    body = {"revision": _get(api, review_id).json()["revision"]} | body
    return api.put(f"/v1/credit-reviews/{review_id}/{what}", json=body, headers=who)


def _confirm(api, review_id, who=RIYA, **body):
    revision = _get(api, review_id).json()["revision"]
    return _step(api, review_id, "confirm", who, **{"revision": revision} | body)


def _why(r) -> str:
    return r.json()["detail"]["reasons"][0]


def test_from_documents_to_a_locked_result(api):
    review_id = _read(api)
    review = _get(api, review_id).json()
    assert (review["status"], review["years"], review["open"], review["concerns"]) == ("checking", [2025, 2024], 0, [])
    latest = review["results"]["years"][0]
    # EBITDA 3,100 + 900 + 1,500 = 5,500 over 2,500 of debt payments
    assert (latest["ebitda"], latest["ratios"]["dscr"]["value"]) == ("5500000", "2.20")
    assert [(x["outcome"], x["actual"]) for x in review["results"]["limits"]] == [
        ("pass", "2.20"),
        ("breach", "1.54"),
        ("by_hand", None),
    ]
    assert _confirm(api, review_id).status_code == 200
    done = _get(api, review_id).json()
    assert done["status"] == "confirmed" and done["results"] == review["results"]
    assert [e["event"] for e in done["history"]] == ["started", "read", "confirmed"]
    listed = api.get("/v1/credit-reviews", headers=RAJ).json()
    assert listed["total"] == 1 and listed["reviews"][0]["limits"] == {"pass": 1, "breach": 1, "by_hand": 1}


def test_a_number_the_ai_made_up_stays_out_of_the_maths_until_a_person_settles_it(api, model):
    model.figures[0]["printed"] = "9"  # interest
    review_id = _read(api)
    review = _get(api, review_id).json()
    assert review["open"] == 1
    assert review["results"]["limits"][0]["outcome"] == "unknown"
    assert "interest expense" in review["results"]["limits"][0]["why"]
    assert _confirm(api, review_id).status_code == 422

    change = {"key": "interest_expense", "year": 2025, "action": "set", "value": "900,000"}
    assert _change(api, review_id, "figures", **change).status_code == 200
    after = _get(api, review_id).json()
    assert after["results"]["years"][0]["ratios"]["dscr"]["value"] == "2.20"
    assert after["history"][-1]["note"] == "Interest expense 2025: 9,000 changed to 900,000"
    assert _confirm(api, review_id).status_code == 200


def test_accept_and_remove(api, model):
    model.figures[0]["year"] = 2024  # now 2024 has two interest numbers and 2025 has none
    review_id = _read(api)
    assert _change(api, review_id, "figures", key="interest_expense", year=2024, action="accept").status_code == 200
    assert _get(api, review_id).json()["open"] == 0
    assert _change(api, review_id, "figures", key="net_income", year=2024, action="remove").status_code == 200
    left = [(f["key"], f["year"]) for f in _get(api, review_id).json()["figures"]]
    assert ("net_income", 2024) not in left and ("interest_expense", 2024) in left


@pytest.mark.parametrize("change", [
    {"key": "interest_expense", "year": 2025, "action": "set", "value": "about 900"},
    {"key": "interest_expense", "year": 2025, "action": "set", "value": "9" * 20},
    {"key": "interest_expense", "year": 2019, "action": "set", "value": "9"},
    {"key": "magic", "year": 2025, "action": "set", "value": "9"},
])  # fmt: skip
def test_nonsense_figures_are_refused(api, change):
    assert _change(api, _read(api), "figures", **change).status_code == 422


def test_limits_can_be_changed_added_and_removed(api):
    review_id = _read(api)
    new = {"action": "set", "metric": "debt_to_equity", "kind": "max", "value": "1.60"}
    assert _change(api, review_id, "limits", id=2, **new).status_code == 200
    assert _change(api, review_id, "limits", id=3, action="remove").status_code == 200
    assert _change(api, review_id, "limits", action="set", metric="interest_coverage", value="7").status_code == 200
    limits = _get(api, review_id).json()["results"]["limits"]
    assert [(x["id"], x["outcome"]) for x in limits] == [(1, "pass"), (2, "close"), (3, "breach")]
    assert _change(api, review_id, "limits", action="set", metric="other", value="7").status_code == 422
    assert _change(api, review_id, "limits", id=99, action="remove").status_code == 422


def test_statements_that_do_not_add_up_need_a_reason(api):
    review_id = _read(api)
    _change(api, review_id, "figures", key="total_assets", year=2025, action="set", value="34,000,000")
    review = _get(api, review_id).json()
    assert len(review["concerns"]) == 1 and "Total assets" in review["concerns"][0]
    assert _confirm(api, review_id).status_code == 422
    assert _confirm(api, review_id, note="Restated, see note 4.").status_code == 200


def test_the_checks_are_as_exact_as_the_printed_numbers(api, harbour, model):
    harbour.documents = Harbour.documents | {"risk-doc": "In millions. 2025 assets 96.3 liabilities 59.4 equity 36.0"}
    lines = [("total_assets", "96.3"), ("total_liabilities", "59.4"), ("shareholders_equity", "36.0")]
    model.figures = [{"key": k, "year": 2025, "printed": p, "passage": 1} for k, p in lines]
    model.unit = "millions"
    assert "Total assets" in _get(api, _read(api)).json()["concerns"][0]


def test_a_document_that_was_only_partly_read_is_a_concern(api, harbour):
    harbour.total = 300
    assert "1 of its 300 passages" in _get(api, _read(api)).json()["concerns"][0]


def test_a_confirmed_review_is_locked_until_it_is_reopened(api):
    review_id = _read(api)
    _confirm(api, review_id)
    assert _change(api, review_id, "limits", id=1, action="remove").status_code == 409
    assert _step(api, review_id, "read").status_code == 409
    assert api.delete(f"/v1/credit-reviews/{review_id}", headers=RIYA).status_code == 409
    assert _step(api, review_id, "reopen", note=" ").status_code == 422
    assert _step(api, review_id, "reopen", note="New statements came in.").status_code == 200
    assert api.delete(f"/v1/credit-reviews/{review_id}", headers=RIYA).status_code == 409  # it was signed once
    assert _confirm(api, review_id).status_code == 200


def test_only_people_who_can_read_every_document_see_it(api):
    review_id = _read(api)
    assert _get(api, review_id, WILL).status_code == 404
    assert api.get("/v1/credit-reviews", headers=WILL).json() == {"reviews": [], "total": 0}
    assert _confirm(api, review_id, WILL).status_code == 404


def test_a_colleague_can_look_but_not_change(api):
    review_id = _read(api)
    assert _get(api, review_id, RAJ).json()["mine"] is False
    assert _confirm(api, review_id, RAJ).status_code == 403
    assert _change(api, review_id, "limits", who=RAJ, id=1, action="remove").status_code == 403
    assert _step(api, review_id, "read", RAJ).status_code == 403


def test_who_can_start(api):
    assert _start(api, WILL, statement_docs=["wealth-doc"], terms_docs=[]).status_code == 403
    assert _start(api, statement_docs=["wealth-doc"]).status_code == 422
    assert _start(api, statement_docs=[]).status_code == 422


def test_an_old_screen_cannot_overwrite_a_newer_change(api):
    review_id = _read(api)
    body = {"revision": 1, "key": "net_income", "year": 2025, "action": "remove"}
    r = api.put(f"/v1/credit-reviews/{review_id}/figures", json=body, headers=RIYA)
    assert r.status_code == 409


@pytest.mark.parametrize(("error", "status", "words"), [
    (LighthouseError(503, "t", ["stopped"]), 503, "Compliance can restart it"),
    (LighthouseError(429, "t", ["The token budget is used up."]), 429, "token budget"),
    (httpx.ConnectError("down"), 502, "did not respond"),
])  # fmt: skip
def test_when_the_ai_cannot_answer_nothing_changes(api, model, error, status, words):
    review_id = _start(api).json()["id"]
    model.error = error
    r = _step(api, review_id, "read")
    assert r.status_code == status and words in _why(r)
    assert _get(api, review_id).json()["status"] == "new"


def test_harbour_down_shows_nothing(api, harbour):
    review_id = _read(api)
    harbour.down = True
    assert _get(api, review_id).status_code == 502
    assert api.get("/v1/credit-reviews", headers=RIYA).status_code == 502


def test_a_changed_or_deleted_review_is_caught(api, session_factory):
    review_id = _read(api)
    _confirm(api, review_id)
    check = lambda who=AVNI: api.get("/v1/credit-reviews/log/verify", headers=who)  # noqa: E731
    assert check(RIYA).status_code == 403
    assert check().json()["intact"]
    for statement, words in (
        ("update nav_credit_review set borrower = 'Someone else' where id = :i", "not what was confirmed"),
        ("delete from nav_credit_review where id = :i", "is gone"),
    ):
        with session_factory() as s:
            s.execute(text(statement), {"i": review_id})
            s.commit()
        assert words in check().json()["problem"]
        assert _get(api, review_id).status_code in (404, 409)


def test_an_unconfirmed_review_can_be_deleted(api):
    review_id = _read(api)
    assert api.delete(f"/v1/credit-reviews/{review_id}", headers=RIYA).status_code == 200
    assert _get(api, review_id).status_code == 404
    assert api.get("/v1/credit-reviews/log/verify", headers=AVNI).json()["intact"]


def test_a_review_says_what_got_better_and_how_much_room_is_left(api):
    review_id = _read(api)
    found = _get(api, review_id).json()
    assert found["trends"]["ratios"]["debt_to_equity"] == "better"  # 1.54 after 1.79
    assert found["trends"]["ratios"]["dscr"] == "same"  # 2.20 after 2.19
    assert found["trends"]["room"] == [{"id": 1, "percent": 43}]  # 2.20 down to 1.25
    _confirm(api, review_id)
    assert _get(api, review_id).json()["trends"] == found["trends"]
