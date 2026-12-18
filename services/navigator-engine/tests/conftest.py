from __future__ import annotations

import pytest
from northstar_contracts import InferenceResponse, SearchHit


@pytest.fixture
def sample_hits() -> list[SearchHit]:
    return [
        SearchHit(
            doc_id="policy-1",
            chunk_index=0,
            content="The wire transfer limit is fifty thousand dollars per day.",
            score=0.92,
        ),
        SearchHit(
            doc_id="policy-1",
            chunk_index=1,
            content="Transfer limits are reviewed annually by the Risk team.",
            score=0.41,
        ),
    ]


@pytest.fixture
def ok_response() -> InferenceResponse:
    return InferenceResponse(
        trace_id="trace-xyz",
        model_id="gpt-4o",
        content="The limit is fifty thousand dollars per day [1].",
        decision="allow",
        cost_estimate=0.0021,
    )
