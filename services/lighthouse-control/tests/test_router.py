from __future__ import annotations

from lighthouse_control.router import choose_model, price


def test_cheap_model_for_extraction():
    assert choose_model("extraction") == "gpt-4o-mini"


def test_frontier_model_for_analysis():
    assert choose_model("analysis") == "gpt-4o"


def test_unknown_task_defaults_to_cheap():
    assert choose_model("something-new") == "gpt-4o-mini"


def test_price_from_total_when_split_unknown():
    # Only a total is known: price it at the model's input rate (gpt-4o input is $0.0025/1k).
    assert price("gpt-4o", 0, 0, 1000) == 0.0025


def test_price_splits_input_and_output():
    # 1000 input at $0.0025/1k + 500 output at $0.01/1k = 0.0025 + 0.005.
    assert price("gpt-4o", 1000, 500) == 0.0075
