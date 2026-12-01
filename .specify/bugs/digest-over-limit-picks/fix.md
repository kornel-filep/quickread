# Bug Fix: Digest agent resubmits 16 picks until it gives up

- **Slug**: digest-over-limit-picks
- **Fixed**: 2026-12-01
- **Assessment**: ./assessment.md
- **Status**: applied

## Summary

`submit_digest` now answers an over-long submit with the count and how many to drop ("16 picks: the digest takes at
most 15, so drop the 1 weakest and submit again"), and on the last attempt keeps the first 15 picks instead of failing,
so one pick too many no longer costs the reader the agent's digest.

## Changes

| File | Change | Notes |
|------|--------|-------|
| `quickread/agents.py` | modified | `submit_digest`: specific error for more than `dg.MAX_ITEMS` picks; first 15 kept on the last attempt |
| `quickread/ledger.py` | modified | failure code `too_many` for the new error |
| `specs/010-quality-ledger/contracts/ledger.md` | modified | lists `too_many` |
| `tests/test_agents.py` | added test | refusal with the count, then a 15-pick submit accepted; three 16-pick submits end with the first 15 |
| `tests/test_ledger.py` | updated test | the new message maps to `too_many` |

## Diff Highlights

```python
extra = len(items) - dg.MAX_ITEMS if isinstance(items, list) else 0
if extra > 0 and state["submits"] + 1 >= MAX_SUBMITS:  # the last attempt keeps the first 15, not no digest
    log.warning("cut the digest from %d to %d picks on the last attempt", len(items), dg.MAX_ITEMS)
    items, extra = items[: dg.MAX_ITEMS], 0
clean, errors = dg.validate({"intro": intro, "items": items}, candidates, topics)
if extra > 0:  # name the fix: the bare limit got the same 16 picks back (.specify/bugs/digest-over-limit-picks)
    errors = [
        f"{len(items)} picks: the digest takes at most {dg.MAX_ITEMS}, so drop the {extra} weakest and submit again"
    ]
```

## Tests Added or Updated

- `tests/test_agents.py::test_too_many_picks_are_sent_back_with_the_count_and_cut_on_the_last_try` — the model is told
  "16 picks ... drop the 1 weakest", its 15-pick resubmit is accepted, the attempt's ledger code is `too_many`; a model
  that sends 16 every time gets a digest of its first 15 picks and no error.
- `tests/test_ledger.py::test_codes` — the new message maps to `too_many`.

## Local Verification

- `uv run pytest tests/test_agents.py tests/test_ledger.py` → 62 passed.
- `uv run ruff format quickread/agents.py` → reformatted the new lines (the first `make check` in bug-test flagged them).
- The agent test fails on the code before the fix (the model is told "items must be a list of 1-15 entries") and passes
  after it.

## Deviations from Assessment

- Added the ledger code `too_many` (`quickread/ledger.py`, `specs/010-quality-ledger/contracts/ledger.md`,
  `tests/test_ledger.py`), as `.specify/bugs/digest-too-few-picks` did for `too_few`: otherwise the quality ledger would
  file the new message as `other`.
- No golden case: the golden ranking set is the case that failed live, and the pick count is nondeterministic, so no
  golden case fails before and passes after on every run. The fake-model test is the deterministic check.

## Follow-ups

- Live check: the next QA run's ranking section produces a digest (digest produced 1.0), and the ledger shows how often
  `too_many` fires.
