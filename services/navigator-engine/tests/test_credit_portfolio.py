"""T-044 step 3: every borrower a manager may see, the worst first."""
# ruff: noqa: F811 (fixtures shared with the memo tests)

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text
from test_credit_memos import _approve, _submitted, api, harbour, model  # noqa: F401
from test_credit_reviews import AVNI, RAJ, RIYA, WILL, _confirm, _get, _read, _start, _step, _why

from navigator_engine.credit_maths import work_out
from navigator_engine.credit_portfolio import to_watch

TODAY = datetime.now(UTC).date()


def _portfolio(api, who=RAJ, **query):
    r = api.get("/v1/credit-reviews/portfolio", params=query, headers=who)
    assert r.status_code == 200, r.text
    return r.json()


def _reviewed(api, borrower="Northern Pine Millwork Ltd.", due=None) -> str:
    review_id = _read(api, borrower=borrower)
    r = _confirm(api, review_id, **({"next_due": due.isoformat()} if due else {}))
    assert r.status_code == 200, r.text
    return review_id


def _names(found) -> list[str]:
    return [r["borrower"] for r in found["borrowers"]]


# --- What is worth a look ---


def _watch(kind: str, limit: str, now: str, before: str) -> list[dict]:
    """A limit on the current ratio: assets of `now` and `before` against liabilities of 100."""
    figures = [
        {"key": key, "year": year, "value": value, "printed": None, "unit": None, "state": "found"}
        for year, assets in ((2025, now), (2024, before))
        for key, value in (("current_assets", assets), ("current_liabilities", "100"))
    ]
    limits = [
        {"id": 1, "metric": "current_ratio", "name": "Current ratio", "kind": kind, "value": limit, "printed": limit,
         "state": "found", "condition": None}
    ]  # fmt: skip
    return to_watch(limits, work_out([2025, 2024], figures, limits))


@pytest.mark.parametrize(("kind", "limit", "now", "before", "expected"), [
    ("min", "1.25", "300", "300", None),  # steady and far inside
    ("min", "1.25", "200", "210", None),  # a little worse, still years away
    ("min", "1.25", "180", "250", ("pass", True)),  # the same fall again gives 1.10
    ("min", "1.25", "130", "128", ("close", False)),  # close, but getting better
    ("min", "1.25", "130", "150", ("close", True)),
    ("min", "1.25", "110", "200", ("breach", False)),  # already broken, so nothing is coming
    ("max", "3.00", "230", "140", ("pass", True)),
    ("max", "3.00", "230", "290", None),
])  # fmt: skip
def test_a_limit_is_listed_when_it_is_broken_close_or_one_more_such_year_away(kind, limit, now, before, expected):
    found = _watch(kind, limit, now, before)
    assert [(x["outcome"], x["heading"]) for x in found] == ([expected] if expected else [])


def test_a_listed_limit_shows_both_years():
    [found] = _watch("min", "1.25", "180", "250")
    assert (found["name"], found["actual"], found["before"]) == ("Current ratio", "1.80", "2.50")


# --- The list ---


def test_one_row_for_a_borrower_with_what_a_manager_needs(api):
    review_id = _reviewed(api, due=TODAY + timedelta(days=200))
    found = _portfolio(api)
    [row] = found["borrowers"]
    assert row["review_id"] == review_id and row["year"] == 2025 and row["level"] == "breach"
    assert [(x["actual"], x["before"]) for x in row["watch"]] == [("1.54", "1.79")]
    assert row["by_hand"] == 1 and row["memo"] is None and row["in_progress"] is None
    assert row["next_due"] == (TODAY + timedelta(days=200)).isoformat() and not row["due_soon"]
    assert found["total"] == 1
    assert found["counts"] == {"all": 1, "breach": 1, "watch": 0, "due": 0, "memo": 0, "open": 0}


def test_the_latest_confirmed_review_counts_and_a_newer_one_is_mentioned(api):
    _reviewed(api)
    second = _reviewed(api, "NORTHERN  pine millwork ltd.")  # the same borrower, typed differently
    third = _start(api).json()["id"]
    [row] = _portfolio(api)["borrowers"]
    assert row["review_id"] == second and row["in_progress"] == third


def test_a_borrower_that_was_never_confirmed_is_listed_without_results(api):
    review_id = _read(api)
    [row] = _portfolio(api)["borrowers"]
    assert (row["level"], row["review_id"], row["watch"], row["next_due"]) == ("open", review_id, [], None)


def test_the_views_and_the_order(api):
    _reviewed(api, "Fine Ltd.", TODAY + timedelta(days=300))
    _reviewed(api, "Late Ltd.", TODAY + timedelta(days=30))
    _read(api, borrower="Open Ltd.")
    assert _names(_portfolio(api)) == ["Late Ltd.", "Fine Ltd.", "Open Ltd."]  # the same trouble, so by date
    assert _names(_portfolio(api, view="due")) == ["Late Ltd."]
    assert _names(_portfolio(api, view="open")) == ["Open Ltd."]
    assert _names(_portfolio(api, q="fin")) == ["Fine Ltd."]
    second = _portfolio(api, limit=1, offset=1)
    assert _names(second) == ["Fine Ltd."] and second["total"] == 3
    assert api.get("/v1/credit-reviews/portfolio?view=nonsense", headers=RAJ).status_code == 422


def test_the_memo_waiting_approved_and_out_of_date(api):
    review_id, page_id = _submitted(api)
    [row] = _portfolio(api, view="memo")["borrowers"]
    assert row["memo"] == {"page_id": page_id, "status": "in_review", "current": True}
    assert _approve(api, page_id).status_code == 200
    assert _portfolio(api)["borrowers"][0]["memo"]["status"] == "approved"
    # Reopened, corrected and confirmed again: the memo is still approved, but for older figures.
    _step(api, review_id, "reopen", note="Late change")
    revision = _get(api, review_id).json()["revision"]
    change = {"revision": revision, "key": "interest_expense", "year": 2024, "action": "set", "value": "880,000"}
    assert api.put(f"/v1/credit-reviews/{review_id}/figures", json=change, headers=RIYA).status_code == 200
    assert _confirm(api, review_id, note="Checked").status_code == 200
    assert _portfolio(api)["borrowers"][0]["memo"] == {"page_id": page_id, "status": "approved", "current": False}


def test_neither_the_list_nor_the_counts_show_what_someone_cannot_read(api):
    _reviewed(api)
    found = _portfolio(api, WILL)
    assert found["borrowers"] == [] and found["total"] == 0 and set(found["counts"].values()) == {0}


# --- The due date ---


def test_the_next_review_is_a_year_away_unless_the_reviewer_says_otherwise(api):
    review = _get(api, _reviewed(api)).json()
    assert review["next_due"] == (TODAY + timedelta(days=365)).isoformat()
    assert review["history"][-1]["note"] == f"Next review due {review['next_due']}."


def test_a_review_past_its_date_is_overdue(api, monkeypatch):
    class Later(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime.now(tz) + timedelta(days=400)

    _reviewed(api)
    assert not _portfolio(api)["borrowers"][0]["overdue"]
    monkeypatch.setattr("navigator_engine.credit_portfolio.datetime", Later)
    [row] = _portfolio(api, view="due")["borrowers"]
    assert row["overdue"] and row["due_soon"]


@pytest.mark.parametrize("days", [0, -5, 366 * 3])
def test_a_due_date_has_to_make_sense(api, days):
    review_id = _read(api)
    r = _confirm(api, review_id, next_due=(TODAY + timedelta(days=days)).isoformat())
    assert r.status_code == 422 and "next review" in _why(r)


def test_another_due_date_does_not_make_the_memo_outdated(api):
    review_id, page_id = _submitted(api)
    _step(api, review_id, "reopen", note="Sooner next time")
    assert _confirm(api, review_id, next_due=(TODAY + timedelta(days=90)).isoformat()).status_code == 200
    assert _approve(api, page_id).status_code == 200


@pytest.mark.parametrize("change", ["next_due = next_due + 400", "next_due = NULL", "borrower = 'Else Ltd.'"])
def test_a_confirmed_review_changed_in_the_database_is_noticed(api, session_factory, change):
    review_id = _reviewed(api)
    assert api.get("/v1/credit-reviews/log/verify", headers=AVNI).json()["intact"]
    with session_factory() as s:
        s.execute(text("UPDATE nav_credit_review SET " + change))
        s.commit()
    assert not api.get("/v1/credit-reviews/log/verify", headers=AVNI).json()["intact"]
    assert _get(api, review_id).status_code == 409
    [row] = _portfolio(api)["borrowers"]
    assert (row["level"], row["watch"], row["next_due"]) == ("altered", [], None)
