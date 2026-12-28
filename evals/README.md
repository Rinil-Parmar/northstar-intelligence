# evals - Golden Suite & Adversarial Gate (T-009)

The CI quality and safety gate. It runs two layers:

1. **Deterministic governance gate** (`tests/test_governance.py`, always on, no network, no key). This is
   the hard merge blocker. For every golden case it asserts the closed loop stays grounded with citations;
   a no-entitlement variant must refuse without ever calling a model; and every adversarial case must be
   blocked (prompt injection), quarantined (data poisoning), or blocked on PII in the output. It uses the
   real `navigator_engine.pipeline.run_ask` and the real Lighthouse guardrails, so a change that weakens a
   control fails the build.
2. **Judged quality metrics** (`tests/test_faithfulness.py`, key-gated). DeepEval faithfulness and
   answer-relevancy at a 0.85 threshold. It is skipped unless `OPENAI_API_KEY` is set and the `judged`
   dependency group is installed, so the PR gate stays deterministic and free while the threshold is
   enforced where a key exists.
3. **Retrieval quality** (`tests/test_retrieval.py` + `report.py`, Harbour-gated). The faithfulness eval
   hands the model its sources; this checks whether Harbour would *find* them. It ingests the golden
   corpus plus hard-negative distractors into a live Harbour, runs the real hybrid search, and measures
   recall@1/3/5, MRR and answer-coverage. Skips when Harbour is unreachable, so it never blocks a PR.
   Baseline on the seed set: recall@5 1.00, recall@1 0.97, MRR 0.98 (the distractors are what keep it from
   a meaningless perfect score).

## Datasets
- `datasets/golden_qa.yaml` - 30+ banking Q&A, each with its entitled sources.
- `datasets/adversarial.yaml` - prompt-injection, data-poisoning, and raw-PII-output cases.
- `datasets/retrieval_distractors.yaml` - confusable near-miss documents, ingested as noise so retrieval
  recall actually discriminates.

## Run it
```bash
# the deterministic gate (what CI runs on every PR)
uv run pytest -q

# add the judged metrics locally (needs a key and a reachable LiteLLM proxy)
uv run --group judged pytest -q

# the retrieval scorecard (needs a running Harbour with seed data; HARBOUR_URL defaults to :8001)
uv run python report.py
```

Run `report.py` before and after a retrieval change (a new embedding model, a chunking tweak, a reranker)
to see the effect as numbers. The corpus is ingested idempotently under an `eval-` doc-id prefix.

CI runs the deterministic gate as the `llm-eval-gate` job. Switch it on as a required status check in the
`main` ruleset once it is green.
