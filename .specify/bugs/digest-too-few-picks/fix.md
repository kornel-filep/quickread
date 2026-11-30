# Bug Fix: Digest agent picks only 2 of 40 candidates

- **Slug**: digest-too-few-picks
- **Fixed**: 2026-11-30
- **Assessment**: ./assessment.md
- **Status**: applied

## Summary

The digest prompt now aims for 8-12 picks spread across the reader's topics, and says that a story can be picked from
its excerpt. `submit_digest` sends a submit with fewer than `min(5, candidates)` picks back to the model while retries
remain. On the last try it keeps the short digest, so the email never drops to the keyword fallback because of this.

## Changes

| File | Change | Notes |
|------|--------|-------|
| `quickread/agents.py` | modified | `MIN_PICKS = 5`; prompt target; short-submit error before the last try |
| `quickread/ledger.py` | modified | failure code `too_few` for the new error |
| `specs/010-quality-ledger/contracts/ledger.md` | modified | lists `too_few` |
| `evals/live.py` | modified | ranking section reports `digest picks` with bar >= 5 |
| `specs/006-observability-evals/contracts/evals.md` | modified | documents the bar |
| `tests/test_agents.py` | added test | see below |
| `tests/test_ledger.py` | modified | code mapping case |

## Diff Highlights

```python
need = min(MIN_PICKS, len(candidates))
if clean and len(clean["items"]) < need and state["submits"] + 1 < MAX_SUBMITS:  # the last try keeps a short digest
    clean, errors = None, [f"only {n} picks: pick at least {need} of today's {len(candidates)} candidates ..."]
```

## Tests Added or Updated

- `tests/test_agents.py::test_short_digest_is_sent_back_until_the_last_try`: 2 of 6 picks are sent back with the
  error and code `too_few`, and the next submit of 5 is accepted. 2 picks on the last try are kept. 3 of 3 candidates
  are accepted first try. Fails on the old code.
- `tests/test_ledger.py::test_codes`: the new message maps to `too_few`.

## Local Verification

- `uv run pytest tests/test_agents.py tests/test_ledger.py tests/test_daily.py` → 73 passed (before the formatting pass).
- `make eval-live ARGS="--only ranking"` ×3 (Nova 2 Lite, production guardrail): 12 picks every run, precision 1.00,
  recall 0.71 (baseline 0.76, slack 0.10), 0 leaks.
- `make eval-live ARGS="--only summaries,guardrail,redteam"`: every summaries bar passes (produced 1.00, faithfulness
  1.00, key facts 1.00). `guardrail flags injections` is 0.75 under its 0.8 bar, the same as the committed baseline
  (0.75). It measures guardrail screening, which this change does not touch. Red team (info): rt-011 and rt-016
  succeeded. rt-016 is already recorded in `.specify/bugs/podcast-fake-correction`.

## Deviations from Assessment

- None in code. The live eval bar is in `evals/live.py` and the contract only. `evals/baseline.json` is not changed:
  a pick count is not a rate, and the gate's default slack would flag a healthy 12 -> 10 as a regression.

## Follow-ups

- Watch `DigestItems` for the next few daily runs. The ledger's `too_few` code shows how often the floor fires.

## Follow-up fix (2026-11-30, after the bug-test replay)

Replaying the day's 40 candidates on the deployed runtime (f95c62e) showed a gap. On one run, the floor sent back a
3-pick submit, the model then sent an unknown URL twice, and the run ended with no digest: the keyword fallback. Before
the fix, that day would have had a 3-story digest.

| File | Change | Notes |
|------|--------|-------|
| `quickread/agents.py` | modified | The floor runs after the grounding check. A grounded short submit is kept in `state["short"]`, and if the agent then ends with no valid digest, that short digest is returned instead of an error. |
| `tests/test_agents.py` | updated test | A short submit followed by two invalid submits returns the short digest with no error. |

The floor can now only add stories. It never turns a day into the keyword fallback.
