from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from lighthouse_control import router
from lighthouse_control.cards import CARDS
from lighthouse_control.config import Settings
from lighthouse_control.registry import _DEFAULTS
from lighthouse_control.router import choose_model, price

PROXY = Path(__file__).parents[3] / "infra/litellm/config.yaml"


def test_the_cheap_model_does_every_job_by_default():
    fields = Settings.model_fields
    assert {fields[f].default for f in ("model_answers", "model_documents", "model_safety")} == {"gpt-6-luna"}


def test_each_job_can_have_its_own_model():
    s = Settings(MODEL_ANSWERS="gpt-6.1-terra", MODEL_DOCUMENTS="gpt-6-luna", MODEL_SAFETY="gpt-6-luna")
    assert (s.model_answers, s.model_documents, s.model_safety) == ("gpt-6.1-terra", "gpt-6-luna", "gpt-6-luna")


def test_each_task_goes_to_the_model_for_its_job():
    assert choose_model("analysis") == router.ANSWERS_MODEL
    assert choose_model("extraction") == choose_model("something-new") == router.DOCUMENTS_MODEL


@pytest.mark.parametrize("model", ["gpt-6-lunar", "gpt-4o", ""])
def test_a_model_we_have_not_approved_stops_the_service(model):
    with pytest.raises(ValueError, match="MODEL_ANSWERS"):
        router.approved("MODEL_ANSWERS", model)


def test_every_model_we_can_choose_is_described_registered_and_on_the_proxy():
    proxy = PROXY.read_text(encoding="utf-8")
    for model in router._PRICES:
        assert CARDS[model].retired_on is None
        assert model in {name for name, *_ in _DEFAULTS}
        assert f"model_name: {model}\n" in proxy


def test_a_retired_model_keeps_its_price_and_its_end_date():
    for model in router._RETIRED_PRICES:
        assert CARDS[model].retired_on == date(2027, 1, 14)
        assert router.COST_RATES[model] > 0


def test_price_from_total_when_split_unknown():
    # Only a total is known: price it at the model's input rate ($1 per 1M).
    assert price("gpt-6.1-terra", 0, 0, 1000) == 0.001


def test_price_splits_input_and_output():
    # 1000 in at $1 per 1M and 500 out at $5 per 1M.
    assert price("gpt-6.1-terra", 1000, 500) == 0.0035
