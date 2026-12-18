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

## Datasets
- `datasets/golden_qa.yaml` - 30+ banking Q&A, each with its entitled sources.
- `datasets/adversarial.yaml` - prompt-injection, data-poisoning, and raw-PII-output cases.

## Run it
```bash
# the deterministic gate (what CI runs on every PR)
uv run pytest -q

# add the judged metrics locally (needs a key and a reachable LiteLLM proxy)
uv run --group judged pytest -q
```

CI runs the deterministic gate as the `llm-eval-gate` job. Switch it on as a required status check in the
`main` ruleset once it is green.
