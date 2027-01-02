"""T-050: questions for the borrower that the AI suggests from a confirmed review."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient
from northstar_contracts import InferenceResponse
from test_credit_reviews import RAJ, RIYA, WILL, Harbour, Model, _change, _confirm, _get, _read, _step, _why

from navigator_engine.api import create_app
from navigator_engine.clients import LighthouseError

GOOD = {"question": "What will bring leverage back under the limit?", "why": "It is 1.54 and the limit is 1.50.",
        "facts": [2], "passages": []}  # fmt: skip
OPEN = {"question": "Who approved the dividends?", "why": "The agreement caps them at 500.", "facts": [],
        "passages": [2]}  # fmt: skip


class Asker(Model):
    """Reads the figures like the review tests do, and suggests questions."""

    questions = [GOOD]
    prompt = ""
    agent = None
    meanwhile = None

    def infer(self, req):
        if "ask this borrower" not in req.question or self.error:
            return super().infer(req)
        self.prompt, self.agent = req.prompt, req.agent_id
        if self.meanwhile:
            self.meanwhile()
        content = json.dumps({"questions": self.questions})
        return InferenceResponse(trace_id="t", model_id="m", content=content, decision="allow", cost_estimate=0)


class Library(Harbour):
    def search(self, req):
        found = [super(Library, self).search(req.model_copy(update={"doc_ids": [d]})) for d in req.doc_ids]
        return found[0].model_copy(
            update={"hits": [h for f in found for h in f.hits], "documents": [d for f in found for d in f.documents]}
        )


@pytest.fixture
def model():
    return Asker()


@pytest.fixture
def api(session_factory, model):
    return TestClient(create_app(retrieval=Library([]), inference=model, session_factory=session_factory))


def _ask(api, review_id, who=RIYA):
    return _step(api, review_id, "questions", who)


def _shown(api, review_id, who=RIYA) -> list[dict]:
    return _get(api, review_id, who).json()["questions"]


def _mark(api, review_id, question_id, useful, who=RIYA):
    return api.put(f"/v1/credit-reviews/{review_id}/questions/{question_id}", json={"useful": useful}, headers=who)


def _confirmed(api) -> str:
    review_id = _read(api)
    assert _confirm(api, review_id).status_code == 200
    return review_id


def test_questions_with_what_they_are_based_on(api, model):
    model.questions = [GOOD, OPEN]
    review_id = _confirmed(api)
    assert _ask(api, review_id).json() == {"kept": 2, "removed": 0}
    first, second = _shown(api, review_id)
    assert first["question"] == GOOD["question"] and first["why"] == GOOD["why"] and first["useful"] is None
    assert first["facts"] == ["Loan limit: Leverage, at most 1.50. The actual is 1.54. It is broken."]
    assert first["sources"] == [["shared-doc", 0]] and second["sources"] == [["shared-doc", 0]]
    assert _shown(api, review_id, RAJ) == [first, second]
    assert model.agent == "credit-review"  # stopping that agent stops this too
    assert "to equity was 1.54 in fiscal 2025, and 1.79 in fiscal 2024. That is better." in model.prompt
    assert "Shareholders' equity was $13,000,000, up 16.9% from $11,120,000 in fiscal 2024." in model.prompt
    assert "Interest expense was" not in model.prompt  # it hardly moved
    event = _get(api, review_id).json()["history"][-1]
    assert event["event"] == "questions" and event["note"] == "2 questions suggested by m, 0 left out by the checks"


@pytest.mark.parametrize("change", [
    {"facts": []},
    {"facts": [99]},
    {"passages": [0]},
    {"question": "Tell us more about leverage."},
    {"question": "Why is it high? What now?"},
    {"question": "?"},
    {"why": " "},
    {"question": "Why did leverage reach 1.79?"},  # not in the fact it names
    {"why": "Sales fell by 30%."},
    {"question": "Should we approve the renewal?"},
    {"why": "We recommend a waiver."},
    {"question": "Who is tok_123?"},
])  # fmt: skip
def test_a_question_that_does_not_hold_up_is_left_out(api, model, change):
    model.questions = [GOOD | change]
    review_id = _confirmed(api)
    assert _ask(api, review_id).json() == {"kept": 1, "removed": 1}
    assert _shown(api, review_id)[0]["question"] != model.questions[0]["question"]


def test_a_broken_limit_always_gets_a_question(api, model):
    model.questions = [OPEN]
    review_id = _confirmed(api)
    _ask(api, review_id)
    ours, theirs = _shown(api, review_id)
    assert ours["question"] == "What is the plan to get back within this limit: Leverage, at most 1.50?"
    assert ours["sources"] == [["shared-doc", 0]] and theirs["question"] == OPEN["question"]


@pytest.mark.parametrize(("question", "kept"), [
    ("Why was $1,600 repaid?", False),  # the statement is in thousands
    ("Why was 1,600 repaid?", False),
    ("Why was $1,600 thousand repaid?", True),
    ("Why was $1.6 million repaid?", False),  # right, but not how this passage or a fact says it
    ("Why was debt repaid in 2025, and what is planned for 2026?", True),
    ("What about 2027?", False),
])  # fmt: skip
def test_an_amount_says_thousands_when_the_statement_is_in_thousands(api, model, question, kept):
    model.questions = [GOOD, {"question": question, "why": "It was repaid.", "facts": [], "passages": [1]}]
    review_id = _confirmed(api)
    assert _ask(api, review_id).json() == {"kept": 1 + kept, "removed": 1 - kept}


def test_a_fact_in_dollars_can_be_told_in_millions(api, model):
    why = "It rose from $11.12 million to $13.0 million."
    equity = {"question": "What added to equity?", "why": why, "facts": [9]}
    model.questions = [GOOD, equity, equity | {"question": "Why?", "why": "It rose to $13.1 million."}]
    review_id = _confirmed(api)
    assert _ask(api, review_id).json() == {"kept": 2, "removed": 1}


def test_the_cut_to_six_keeps_the_question_about_a_broken_limit(api, model):
    model.questions = [OPEN | {"question": f"What about {word}?"} for word in "abcdef"] + [GOOD]
    review_id = _confirmed(api)
    _ask(api, review_id)
    shown = [q["question"] for q in _shown(api, review_id)]
    assert len(shown) == 6 and shown[0] == GOOD["question"]


def test_never_more_than_six_and_none_twice(api, model):
    model.questions = [GOOD] + [GOOD | {"question": f"{'Very ' * i}good question?"} for i in range(9)] + [GOOD]
    review_id = _confirmed(api)
    assert _ask(api, review_id).json()["kept"] == 6


def test_marks_stay_when_asked_again(api, model):
    model.questions = [GOOD, OPEN]
    review_id = _confirmed(api)
    _ask(api, review_id)
    first, _ = _shown(api, review_id)
    assert _mark(api, review_id, first["id"], True, RAJ).status_code == 403
    assert _mark(api, review_id, first["id"], True).status_code == 200
    model.questions = [GOOD, OPEN | {"question": "Were any dividends paid?"}]
    _ask(api, review_id)
    assert [(q["question"], q["useful"]) for q in _shown(api, review_id)] == [
        (GOOD["question"], True), ("Were any dividends paid?", None)
    ]  # fmt: skip
    assert _mark(api, review_id, first["id"], None).status_code == 200
    assert _shown(api, review_id)[0]["useful"] is None
    assert _mark(api, review_id, 999999, True).status_code == 404


def test_only_the_owner_of_a_confirmed_review_can_ask(api):
    review_id = _read(api)
    assert _ask(api, review_id).status_code == 409
    _confirm(api, review_id)
    assert _ask(api, review_id, RAJ).status_code == 403
    assert _ask(api, review_id, WILL).status_code == 403


def test_questions_about_old_figures_are_not_shown(api):
    review_id = _confirmed(api)
    _ask(api, review_id)
    [q] = _shown(api, review_id)
    _step(api, review_id, "reopen", note="A late change")
    assert _shown(api, review_id) == []
    _change(api, review_id, "figures", key="net_income", year=2025, action="set", value="2,290,000")
    assert _confirm(api, review_id, note="Checked by hand").status_code == 200
    assert _shown(api, review_id) == [] and _mark(api, review_id, q["id"], True).status_code == 404


def test_a_review_that_changes_while_the_ai_writes_keeps_nothing(api, model):
    review_id = _confirmed(api)
    model.meanwhile = lambda: _step(api, review_id, "reopen", note="Late")
    assert _ask(api, review_id).status_code == 409


def test_a_stopped_agent_suggests_nothing(api, model):
    review_id = _confirmed(api)
    model.error = LighthouseError(503, "t", ["kill switch"])
    r = _ask(api, review_id)
    assert r.status_code == 503 and "Credit Review is stopped" in _why(r)
