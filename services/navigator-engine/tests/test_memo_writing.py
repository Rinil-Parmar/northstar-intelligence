"""T-044 step 2: what a sentence of the AI has to survive before it reaches a credit memo."""

from __future__ import annotations

import json

import pytest
from northstar_contracts import DocumentRead, InferenceResponse, SearchHit, SearchResponse

from navigator_engine.credit_maths import FIGURES, METRICS
from navigator_engine.memo_writing import (
    NO_SIZE,
    build,
    part,
    summary_changed,
    unfinished,
    unknown_numbers,
    write_memo,
)
from navigator_engine.page_content import clean, plain_text

PASSAGES = [
    "All amounts are in thousands of dollars. 2025 2024 Revenue 48,210 44,905 Inventory 5,400 5,130",
    "Total liabilities to equity of at most 1.50. No dividends over $500,000.",
    "The company makes window frames in Sudbury and has 210 employees. Three customers buy 62% of its output. "
    "A plant fire closed one line for six weeks.",
]
DOCS = ["statements", "terms", "profile"]


def _figure(key, year, value, printed):
    return {
        "key": key, "year": year, "value": value, "printed": printed, "unit": "thousands",
        "doc_id": "statements", "passage": 0, "state": "found", "why": None,
    }  # fmt: skip


def _limit(id_, metric, name, kind, printed):
    return {
        "id": id_, "metric": metric, "name": name, "kind": kind, "value": printed, "printed": printed,
        "condition": None, "doc_id": "terms", "passage": 0, "state": "found", "why": None,
    }  # fmt: skip


def _year(year, ebitda, **ratios):
    values = {k: {"value": ratios.get(k), "why": None if k in ratios else "Needs interest."} for k in METRICS}
    return {"year": year, "ebitda": ebitda, "ebitda_why": None, "ratios": values}


REVIEW = {
    "id": "r1",
    "borrower": "Northern Pine Millwork Ltd.",
    "years": [2025, 2024],
    "figures": [
        _figure("revenue", 2025, "48210000", "48,210"),
        _figure("revenue", 2024, "44905000", "44,905"),
        _figure("net_income", 2025, "-1200000", "(1,200)"),
        _figure("net_income", 2024, "900000", "900"),
    ],
    "limits": [
        _limit(1, "dscr", "Debt service coverage", "min", "1.25"),
        _limit(2, "debt_to_equity", "Leverage", "max", "1.50"),
        _limit(3, "other", "Dividends", "max", "$500,000"),
        _limit(4, "current_ratio", "Current ratio", "min", "1.10"),
    ],
    "results": {
        "years": [
            _year(2025, "5500000", dscr="2.20", debt_to_equity="1.54"),
            _year(2024, "5190000", dscr="2.19", debt_to_equity="1.79"),
        ],
        "limits": [
            {"id": 1, "outcome": "pass", "actual": "2.20", "why": None},
            {"id": 2, "outcome": "breach", "actual": "1.54", "why": None},
            {"id": 3, "outcome": "by_hand", "actual": None, "why": None},
            {"id": 4, "outcome": "unknown", "actual": None, "why": "Needs total current assets."},
        ],
    },
    "concerns": [],
    "names": FIGURES,
    "metrics": {k: {"label": m.label, "formula": m.formula} for k, m in METRICS.items()},
}


class Harbour:
    total = 1

    def search(self, req):
        hits = [SearchHit(doc_id=d, chunk_index=0, content=t, score=0) for d, t in zip(DOCS, PASSAGES, strict=True)]
        return SearchResponse(hits=hits, documents=[DocumentRead(doc_id=d, read=1, total=self.total) for d in DOCS])


class Model:
    def __init__(self, **sections) -> None:
        self.content = json.dumps(sections)

    def infer(self, req):
        self.last = req
        return InferenceResponse(
            trace_id="t", model_id="gpt-4o", content=self.content, decision="allow", cost_estimate=0
        )


def _write(**sections):
    return write_memo(REVIEW, DOCS, ["Risk"], Harbour(), Model(**sections))


GOOD = {"text": "It makes window frames in Sudbury.", "passages": [3]}


def _kept(text: str, *passages: int) -> list[str]:
    return [s.text for s in _write(risks=[{"text": text, "passages": passages}]).sections["risks"]]


# --- One sentence ---


@pytest.mark.parametrize(("text", "passages"), [
    ("It has 210 employees.", [3]),
    ("Three customers buy 62% of its output.", [3]),
    ("Northern Pine Millwork Ltd. Holdings makes frames.", [3]),
    ("Inventory was $5,400 thousand.", [1]),
    ("Dividends may not be over $500,000.", [2]),
    ("A plant fire closed one line for six weeks", [3]),
])  # fmt: skip
def test_a_sentence_that_holds_up_is_kept(text, passages):
    [kept] = _kept(text, *passages)
    assert kept == (text if text.endswith(".") else f"{text}.")


@pytest.mark.parametrize(("text", "passages"), [
    ("Its owners know the business well.", []),  # no source
    ("Its owners know the business well.", [9]),  # a passage that does not exist
    ("Revenue was 48,210.", [1]),  # a confirmed figure, typed a thousand times too small
    ("Inventory was $5,400.", [1]),  # the same mistake with another line of the statement
    ("The company has 250 employees.", [3]),  # not what the source says
    ("The company has 210 employees.", [2]),  # right number, wrong source
    ("Four customers buy most of its output.", [3]),
    ("The plant fire had a significant effect.", [3]),
    ("The limit on leverage is broken, at 1.50.", [2]),  # only code says how a limit came out
    ("The borrower breached its covenants.", [2]),
    ("We recommend renewing the loan.", [2]),
    ("The bank should approve this loan.", [2]),
    ("Its owner is tok_person_ab12.", [3]),
    ("It makes window frames in Sudbury. Its owners are very wealthy.", [3]),
])  # fmt: skip
def test_a_sentence_that_does_not_hold_up_is_left_out(text, passages):
    assert _kept(text, *passages) == []


@pytest.mark.parametrize(("text", "bare"), [
    ("It has $120.0 million of orders.", False),
    ("It has $1,200 thousand of orders.", False),
    ("It has $1,200 of orders.", True),
    ("It has $120.5.", True),
])  # fmt: skip
def test_an_amount_without_its_size_is_recognized(text, bare):
    assert bool(NO_SIZE.search(text)) is bare


def test_what_was_left_out_is_counted():
    draft = _write(business=[GOOD, {"text": "Management is strong.", "passages": []}])
    assert (draft.kept, draft.removed) == (1, 1)


def test_the_model_sees_every_passage_and_none_of_the_results():
    model = Model(business=[GOOD])
    write_memo(REVIEW, DOCS, ["Risk"], Harbour(), model)
    assert model.last.agent_id == "credit-memo"
    assert "[3] (profile)" in model.last.prompt and "window frames" in model.last.prompt
    assert "$48,210,000" not in model.last.prompt and "1.54" not in model.last.prompt


# --- The memo around it ---


def _built(written=None, **sections):
    return build(REVIEW, _write(**({"business": [GOOD]} | sections)), written or {})


def _under(body, heading) -> str:
    return plain_text({"type": "doc", "content": part(body, heading)})


def test_the_memo_is_a_valid_page_with_every_section():
    body, drafted = _built()
    assert clean(body) == body
    summary = _under(body, "Summary")
    assert "Loan limits met: 1 of 2." in summary and "Broken: Leverage (at most 1.50, actual 1.54)." in summary
    assert "$48,210,000" in summary and "-$1,200,000" in summary
    assert "window frames" in _under(body, "The business")
    assert _under(body, "Risks") == "Leverage is 1.54, above the limit of 1.50."  # by code, every time
    assert _under(body, "How the year went") == (
        "Revenue was $48,210,000, up 7.4% from $44,905,000 in fiscal 2024. "
        "EBITDA was $5,500,000, up 6.0% from $5,190,000 in fiscal 2024. "
        "Net income was -$1,200,000, after $900,000 in fiscal 2024."
    )
    missing = _under(body, "What we could not find in the documents")
    for said in ("Dividends", "Current ratio", "Interest expense", "Security for the loan"):
        assert said in missing
    assert drafted["to_write"] == ["Leverage, at most 1.50", "Recommendation"]


def test_a_broken_limit_without_a_ratio_says_why():
    results = REVIEW["results"]
    broken = {"id": 2, "outcome": "breach", "actual": None, "why": "Equity is zero or negative."}
    limits = [broken if x["id"] == 2 else x for x in results["limits"]]
    body, _ = build(REVIEW | {"results": results | {"limits": limits}}, _write(business=[GOOD]), {})
    assert _under(body, "Risks") == "Leverage breaks the limit of 1.50. Equity is zero or negative."


def test_a_memo_without_a_word_from_the_ai_still_has_the_figures():
    body, _ = _built(business=[])
    assert "$48,210,000" in _under(body, "How the year went")
    assert "gave nothing we could use" in _under(body, "The business")


def test_a_long_document_that_was_only_partly_read_is_said_so():
    harbour = Harbour()
    harbour.total = 90
    body, _ = build(REVIEW, write_memo(REVIEW, DOCS, ["Risk"], harbour, Model(business=[GOOD])), {})
    assert "Only 1 of the 90 passages of profile" in plain_text(body)


def _replace(body, heading, *paragraphs):
    nodes = [{"type": "paragraph", "content": [{"type": "text", "text": p}]} for p in paragraphs]
    old = part(body, heading)
    at = next(i for i, n in enumerate(body["content"]) if n is old[0])
    return {"type": "doc", "content": body["content"][:at] + nodes + body["content"][at + len(old) :]}


def test_only_a_person_can_finish_it():
    body, drafted = _built()
    assert unfinished(body, drafted) == ["Leverage, at most 1.50", "Recommendation"]
    body = _replace(body, "Leverage, at most 1.50", "The owners pay in new equity.")
    assert unfinished(body, drafted) == ["Recommendation"]
    assert unfinished(_replace(body, "Recommendation", " . "), drafted) == ["Recommendation"]
    assert unfinished(_replace(body, "Recommendation", "Renew the line."), drafted) == []


def test_a_new_draft_keeps_what_the_person_wrote():
    body, drafted = _built()
    body = _replace(body, "Recommendation", "Renew the line.", "Look again in spring.")
    again, _ = _built({"Recommendation": part(body, "Recommendation")})
    assert unfinished(again, drafted) == ["Leverage, at most 1.50"]
    assert "Look again in spring." in plain_text(again)


def test_numbers_from_nowhere_are_pointed_out():
    body, drafted = _built()
    assert unknown_numbers(body, drafted) == []
    body = _replace(body, "Recommendation", "Cut the line to $2,750,000 by March 31, 2026, as 62% depends on three.")
    [found] = unknown_numbers(body, drafted)
    assert found["number"] == "2,750,000" and "Cut the line to" in found["around"]
    # Drafting again keeps the person's words, and must not make their number one we know.
    again, drafted = _built({"Recommendation": part(body, "Recommendation")})
    assert [n["number"] for n in unknown_numbers(again, drafted)] == ["2,750,000"]


def test_a_changed_table_is_noticed():
    body, drafted = _built()
    assert not summary_changed(body, drafted)
    assert not summary_changed(_replace(body, "Recommendation", "Renew the line."), drafted)
    swapped = json.loads(json.dumps(body).replace("$48,210,000", "$44,905,000"))
    assert summary_changed(swapped, drafted)
