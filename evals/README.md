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
4. **Retrieval ablation** (`tests/test_ablation.py` + `ablation.py`, Harbour-gated). Runs the same set in
   each retrieval mode (keyword / vector / hybrid, via Harbour's `mode` parameter) so the embeddings'
   value is a measured number. On the seed set with offline embeddings: keyword-only recall@5 0.39,
   vector 1.00, hybrid 1.00, for an embedding lift of +0.56 MRR. Keyword is weak because Postgres
   `plainto_tsquery` ANDs every query term, so a question that does not lexically overlap its source finds
   nothing; semantic retrieval is what covers that gap. The gate asserts the invariant (hybrid is no
   worse than the best single mode) rather than hard-coded per-mode numbers, since those move with the
   embedding backend.

5. **Whole answers** (`reading.py`, needs the services and a model). Retrieval can find the right document
   and the answer can still be half of it. This asks 18 real questions in notebooks, where the facts are
   spread over passages, the question follows on from the last one, two documents disagree, or only part of
   it is there. It checks that every fact is in the answer and that the answer is marked grounded, partial
   or neither. Before T-043: 15 complete and 14 marked correctly. After, over three runs: 53 of 54 and 54
   of 54. Since T-048 with gpt-6-luna, over four runs: 71 and 69 of 72. `tests/test_reading.py` checks the scoring and the dataset without a model.

6. **Credit figures** (`credit.py`, needs the services and a model). Runs real credit reviews on four made-up
   borrowers in awkward layouts (older year first, losses in brackets, numbers inside sentences, a quarter
   column) and compares every figure and limit with the right one. The number to watch is "wrong and not
   flagged". On 2026-12-31 with gpt-6-luna: 393 of 393 right over 12 reviews, well under a cent a review. We wrote
   the borrowers ourselves and they are short, so real statements will score lower. `tests/test_credit.py`
   checks the scoring and the dataset without a model.

7. **Credit memos** (`memo.py`, needs the services and a model). Drafts memos for the same four borrowers and
   asks whether each sentence is backed by its passages (a second model call reads them side by side), whether
   the facts a lender needs are there, and whether praise or advice got in. On 2026-12-31 with gpt-6-luna, over 12
   memos: 81 sentences, one marked as unsupported, 78 of 78 facts found. The judge is the same model that
   writes, and we wrote the documents, so read the sentences too (`--show`). `tests/test_memo.py` checks the
   scoring and the dataset without a model.

8. **Agents that stop** (`agents.py`, needs Lighthouse and a model). Runs Policy & Expense and Credit Risk on 68
   made-up cases, with two made-up policies that never enter Harbour, and counts two mistakes apart: finishing alone when a person had to decide, and stopping for
   nothing. The first one may never happen. On 2026-12-31 with gpt-6-luna, over six runs: 0 of 288 and 1 of 120. The rule
   before T-047 finished alone in 40 of 64. We wrote the policies and the cases, so real ones will be harder.
   `tests/test_agents.py` checks the scoring and the dataset without a model.

9. **Questions for the borrower** (`questions.py`, needs Harbour, Lighthouse and a model). Suggests questions for the four
   borrowers from their correct figures, and asks whether every broken limit gets one, whether the reason is backed by what
   the lender has, and whether the answer is already there (a second model call reads them). On 2027-01-02 with gpt-6-luna,
   over 20 reviews: 96 questions, every reason backed, no broken limit missed. It does not say whether a question is worth
   asking, so read them too (`--show`). `tests/test_questions.py` checks the parts that need no model.

## Datasets
- `datasets/golden_qa.yaml` - 30+ banking Q&A, each with its entitled sources.
- `datasets/adversarial.yaml` - prompt-injection, data-poisoning, and raw-PII-output cases.
- `datasets/retrieval_distractors.yaml` - confusable near-miss documents, ingested as noise so retrieval
  recall actually discriminates.
- `datasets/credit.json` - the made-up borrowers, their loan terms, and the figures to find in them.
- `datasets/memo.json` - borrower profiles, and the facts a memo has to hold in each section.
- `datasets/agents.yaml` - two made-up policies, and cases where an agent has to stop or has no reason to.
- `datasets/reading.yaml` - three longer made-up documents, and the notebook questions about them.

## Run it
```bash
# the deterministic gate (what CI runs on every PR)
uv run pytest -q

# add the judged metrics locally (needs a key and a reachable LiteLLM proxy)
uv run --group judged pytest -q

# what the guardrails catch and what they wrongly stop (add --ai to measure the AI check)
uv run python attack_report.py

# the retrieval scorecard (needs a running Harbour with seed data; HARBOUR_URL defaults to :8001)
uv run python report.py

# the keyword/vector/hybrid ablation (shows what the embeddings add over keyword search)
uv run python ablation.py

# real notebook answers, complete and marked honestly (about 20 model calls, under a cent)
uv run --env-file ../.env python reading.py

# credit figures and limits, three runs over the four borrowers (about 24 model calls, one cent)
uv run --env-file ../.env python credit.py 3

# credit memos, six runs over the four borrowers (about 48 model calls, half a minute)
PYTHONPATH=../services/navigator-engine/src uv run --env-file ../.env python memo.py 6 --show

# do the agents stop for a person, two runs over the 68 cases (about 140 model calls)
PYTHONPATH=../services/navigator-engine/src uv run --env-file ../.env python agents.py 2

# suggested questions, three runs over the four borrowers (about 24 model calls, half a minute)
PYTHONPATH=../services/navigator-engine/src uv run --env-file ../.env python questions.py 3 --show

# every eval that needs a model, one after the other
uv run --env-file ../.env python run_all.py
```

To keep a result as evidence for OSFI E-23, add `--save` to `run_all.py`, or to `report.py`, `attack_report.py --ai`,
`reading.py`, `credit.py`, `memo.py`, `questions.py` or `agents.py`. It goes to Lighthouse with the commit it ran on, and it cannot be
removed, so commit first (`run_all.py` insists on it). `reading.py` also counts as the test of the model that answered.
Keep `HARBOUR_URL`, `LIGHTHOUSE_URL` and `NAVIGATOR_URL` on the same setup: a mix of two gives wrong scores.
The evals put made-up documents in Harbour. To keep those out of the real one, run them on a test copy and set
`EVIDENCE_URL` to the real Lighthouse. Only the results go there, and each one says it ran on a test copy.

Load test for the control plane. No model runs, so it is free, but it writes audit records that cannot be
removed: point it at a throwaway Lighthouse and database.
```bash
LIGHTHOUSE_URL=http://127.0.0.1:8102 uv run python load_test.py --users 20 --seconds 20
```
Run it twice: the first run after a start also pays for opening the database connections.

Run `report.py` before and after a retrieval change (a new embedding model, a chunking tweak, a reranker)
to see the effect as numbers. The corpus is ingested idempotently under an `eval-` doc-id prefix.

CI runs the deterministic gate as the `llm-eval-gate` job. Switch it on as a required status check in the
`main` ruleset once it is green.
