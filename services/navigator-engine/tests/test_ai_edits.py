"""T-050: how much of the AI's work people keep."""
# ruff: noqa: F811 (fixtures shared with the memo tests)

from __future__ import annotations

from sqlalchemy import select
from test_credit_memos import _approve, _fill, _memo, _page, _save, _submit, api, harbour, model  # noqa: F401
from test_credit_reviews import RIYA, _change, _confirm, _read, _step

from navigator_engine.ai_edits import Edits, figure_edits, memo_edits, what_was_read
from navigator_engine.db import AiEdit


def _figure(key, value, year=2025):
    return {"key": key, "year": year, "value": value}


def _limit(id_, value, metric="dscr", kind="min"):
    return {"id": id_, "metric": metric, "kind": kind, "value": value}


def test_figures_and_limits_are_kept_corrected_removed_or_added():
    read = what_was_read([_figure("revenue", "100"), _figure("net_income", "5"), _figure("income_tax", "1")],
                         [_limit(1, "1.25"), _limit(2, None, "other")])  # fmt: skip
    figures = [_figure("revenue", "100.0"), _figure("net_income", "6"), _figure("total_assets", "9")]
    limits = [_limit(1, "1.25"), _limit(2, "3", "debt_to_ebitda", "max")]
    assert figure_edits(read, figures, limits) == Edits(2, 2, 1, 1)


def _page_with(*paragraphs):
    return {"type": "doc", "content": [
        {"type": "paragraph", "content": [{"type": "text", "text": p}]} for p in paragraphs
    ]}  # fmt: skip


def test_memo_sentences_are_kept_reworded_or_removed():
    ai = ["It makes window frames in Sudbury.", "It sells to three large builders.", "The plant burned down in May."]
    new = "It makes window frames in Sudbury. It sells to two large builders in Ontario."
    body = _page_with(new, "Renew the line.")
    assert memo_edits(ai, body) == Edits(kept=1, changed=1, removed=1)
    assert memo_edits(ai, _page_with("Renew the line.")) == Edits(removed=3)
    assert memo_edits([], body) == Edits()


def _counted(session_factory) -> dict[str, tuple[int, ...]]:
    with session_factory() as s:
        return {e.kind: (e.kept, e.changed, e.removed, e.added) for e in s.scalars(select(AiEdit))}


def test_a_review_is_counted_once_however_often_it_is_confirmed(api, session_factory):
    review_id = _read(api)
    assert _counted(session_factory) == {}  # not before a person has confirmed it
    _change(api, review_id, "figures", key="net_income", year=2024, action="set", value="2,110,000")  # the same number
    _confirm(api, review_id)
    assert _counted(session_factory) == {"figures": (21, 0, 0, 0)}
    _step(api, review_id, "reopen", note="One more look")
    _change(api, review_id, "limits", id=3, action="remove")
    _change(api, review_id, "figures", key="revenue", year=2025, action="set", value="48,210,000")
    assert _confirm(api, review_id).status_code == 200
    assert _counted(session_factory) == {"figures": (20, 0, 1, 1)}


def test_a_memo_is_counted_when_it_is_approved_and_not_again_for_the_next_version(api, session_factory):
    _, page_id = _memo(api)
    body = _page(api, page_id).json()["body"]
    for node in body["content"]:
        for inline in node.get("content", []):
            if inline.get("text") == "It makes window frames in Sudbury.":
                inline["text"] = "It makes wooden window frames in Sudbury."
    assert _save(api, page_id, body).status_code == 200
    _fill(api, page_id, "Leverage, at most 1.50", "The owners add equity.")
    _fill(api, page_id, "Recommendation", "Renew the line.")
    _submit(api, page_id)
    assert "memo" not in _counted(session_factory)
    assert _approve(api, page_id).status_code == 200
    assert _counted(session_factory)["memo"] == (0, 1, 0, 0)

    assert api.post(f"/v1/pages/{page_id}/new-version", headers=RIYA).status_code == 200
    _submit(api, page_id)
    revision = _page(api, page_id).json()["revision"]
    assert _approve(api, page_id, version=2, revision=revision).status_code == 200
    with session_factory() as s:
        assert len(s.scalars(select(AiEdit).where(AiEdit.kind == "memo")).all()) == 1
