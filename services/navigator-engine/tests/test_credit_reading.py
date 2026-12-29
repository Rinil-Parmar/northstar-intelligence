"""T-044: what the AI copied is checked against the document before anyone relies on it."""

from __future__ import annotations

import json

import pytest
from northstar_contracts import DocumentRead, InferenceResponse, SearchHit, SearchResponse

from navigator_engine.credit_reading import CannotRead, read_documents

STATEMENT = [
    "Northern Pine Millwork Ltd. Income statement for the year ended December 31. In thousands of dollars. 2025 2024",
    "Revenue 48,210 44,905 Interest expense (912) (870) Income before income taxes 3,104 2,870 Income tax (822) (760) "
    "Net income 2,282 2,110",
    "Total assets 33,140 31,020 Total liabilities 20,090 19,900 Total shareholders' equity 13,050 11,120",
]
TERMS = ["The Borrower shall maintain a Debt Service Coverage Ratio of not less than 1.25 to 1.00, tested annually."]


class Harbour:
    def __init__(self, **documents: list[str]) -> None:
        self.documents = documents
        self.asked = []

    def search(self, req):
        self.asked.append(req)
        passages = self.documents.get(req.doc_ids[0], [])
        return SearchResponse(
            hits=[SearchHit(doc_id=req.doc_ids[0], chunk_index=i, content=c, score=0) for i, c in enumerate(passages)],
            documents=[DocumentRead(doc_id=req.doc_ids[0], read=len(passages), total=len(passages))],
        )


class Model:
    """Answers the statements question, then the limits question."""

    def __init__(self, figures, limits=(), unit="thousands") -> None:
        self.answers = {"figures": {"unit": unit, "figures": figures}, "limits": {"limits": list(limits)}}
        self.requests = []

    def infer(self, req):
        self.requests.append(req)
        answer = self.answers["limits" if "limits" in req.question else "figures"]
        text = answer if isinstance(answer, str) else f"```json\n{json.dumps(answer)}\n```"
        return InferenceResponse(trace_id="t", model_id="m", content=text, decision="allow", cost_estimate=0)


def fig(key="revenue", printed="48,210", year=2025, passage=2):
    return {"key": key, "year": year, "printed": printed, "passage": passage}


def limit(metric="dscr", printed="1.25", kind="min", passage=1, **extra):
    return {"metric": metric, "name": "DSCR", "kind": kind, "printed": printed, "passage": passage} | extra


def read(figures, limits=(), statement=STATEMENT, **kw):
    model = Model(figures, limits, **kw)
    return read_documents(["fs"], ["loan"], ["Risk"], Harbour(fs=statement, loan=TERMS), model)


def one(figures, **kw):
    return read(figures, **kw).figures[0]


def test_a_number_that_is_in_its_passage_is_found_and_scaled_by_code():
    f = one([fig()])
    assert (f["value"], f["printed"], f["state"], f["doc_id"], f["passage"]) == ("48210000", "48,210", "found", "fs", 1)


def test_a_wrong_passage_is_corrected():
    assert one([fig(passage=3)])["passage"] == 1


@pytest.mark.parametrize("printed", ["48,120", "8,210", "48,211"])
def test_a_number_that_is_not_in_the_document_needs_a_person(printed):
    f = one([fig(printed=printed)])
    assert f["state"] == "unsure"


def test_a_year_the_document_never_mentions_needs_a_person():
    assert "2019" in one([fig(year=2019)])["why"]


def test_wrong_units_need_a_person():
    assert "thousands" in one([fig()], unit="dollars")["why"]
    assert "millions" in one([fig()], unit="millions")["why"]


def test_two_different_numbers_for_one_figure_need_a_person():
    f = one([fig(), fig(printed="44,905")])
    assert f["state"] == "unsure" and "44,905" in f["why"]
    assert one([fig(), fig()])["state"] == "found"


def test_brackets_on_an_expense_are_not_a_minus_but_a_loss_is():
    by = {f["key"]: f["value"] for f in read([fig("interest_expense", "(912)"), fig("net_income", "(2,282)")],
          statement=[*STATEMENT, "Net loss (2,282)"]).figures}  # fmt: skip
    assert by == {"interest_expense": "912000", "net_income": "-2282000"}


def test_the_sign_of_tax_follows_the_incomes_around_it():
    figures = [fig("income_before_tax", "3,104"), fig("income_tax", "(822)"), fig("net_income", "2,282")]
    assert {f["key"]: f["value"] for f in read(figures).figures}["income_tax"] == "822000"


def test_only_the_two_latest_years_and_known_figures_are_kept():
    statement = [*STATEMENT, "2023 Revenue 40,000"]
    found = read([fig(), fig(year=2024, printed="44,905"), fig(year=2023, printed="40,000"), fig("magic")],
                 statement=statement)  # fmt: skip
    assert found.years == [2025, 2024]
    assert [(f["key"], f["year"]) for f in found.figures] == [("revenue", 2025), ("revenue", 2024)]


def test_limits_are_checked_the_same_way():
    found = read([fig()], [limit(), limit(printed="3.50", metric="debt_to_ebitda", kind="max"), limit(metric="capex")])
    assert [(x["metric"], x["value"], x["state"]) for x in found.limits] == [
        ("dscr", "1.25", "found"),
        ("debt_to_ebitda", "3.50", "unsure"),
        ("other", "1.25", "found"),
    ]
    assert [x["id"] for x in found.limits] == [1, 2, 3]


def test_the_model_runs_under_its_own_name_and_only_our_question_counts_as_typed():
    model = Model([fig()])
    read_documents(["fs"], ["loan"], ["Risk"], Harbour(fs=STATEMENT, loan=TERMS), model)
    assert {r.agent_id for r in model.requests} == {"credit-review"}
    assert all(r.prompt.endswith(r.question) and "Northern Pine" not in r.question for r in model.requests)


@pytest.mark.parametrize("answer", ["I cannot do that.", '{"figures": "none"}', "{", ""])
def test_an_answer_that_is_not_the_agreed_shape_is_refused(answer):
    model = Model([])
    model.answers["figures"] = answer
    with pytest.raises(CannotRead):
        read_documents(["fs"], [], ["Risk"], Harbour(fs=STATEMENT), model)


def test_one_bad_answer_is_asked_again():
    model = Model([fig()])
    good = model.infer
    model.infer = lambda req: (setattr(model, "infer", good), good(req).model_copy(update={"content": "Sorry."}))[1]
    found = read_documents(["fs"], [], ["Risk"], Harbour(fs=STATEMENT), model)
    assert len(found.figures) == 1 and len(model.requests) == 2


def test_statements_without_figures_and_missing_documents_are_refused():
    with pytest.raises(CannotRead, match="No yearly figures"):
        read([])
    with pytest.raises(CannotRead, match="not available"):
        read_documents(["gone"], [], ["Risk"], Harbour(), Model([fig()]))
