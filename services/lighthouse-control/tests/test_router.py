from __future__ import annotations

from lighthouse_control.router import choose_model, estimate_cost


def test_cheap_model_for_extraction():
    assert choose_model("extraction") == "gpt-4o-mini"


def test_frontier_model_for_analysis():
    assert choose_model("analysis") == "gpt-4o"


def test_unknown_task_defaults_to_cheap():
    assert choose_model("something-new") == "gpt-4o-mini"


def test_cost_estimate():
    assert estimate_cost("gpt-4o", 1000) == 0.0025
