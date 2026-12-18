from __future__ import annotations

from navigator_engine.telemetry import current_trace_id


def test_no_trace_id_outside_a_span():
    # With no active span there is nothing to correlate, so the helper returns None and callers
    # fall back to a fresh id. The positive (32-hex) path is covered end to end in test_api and in
    # Lighthouse's test_trace_propagation.
    assert current_trace_id() is None
