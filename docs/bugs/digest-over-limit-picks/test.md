# Bug Verification: Digest agent resubmits 16 picks until it gives up

- **Slug**: digest-over-limit-picks
- **Tested**: 2026-12-01
- **Assessment**: ./assessment.md
- **Fix**: ./fix.md
- **Result**: verified

## Summary

The offline reproduction (a model that submits 16 picks three times) lost the digest before the fix and keeps the first
15 picks after it, and a 16-pick submit is now refused with the count and how many to drop. On the deployed digest
agent (this PR's eval gate, Nova 2 Lite, the 40 golden ranking candidates) the ranking section produced a digest of 14
picks. That live run did not hit the 16-pick path, which is nondeterministic. No regression from the fix.

## Checks Performed

| Check | Command / Action | Result | Notes |
|-------|------------------|--------|-------|
| Reproduction (offline, before and after) | `uv run pytest tests/test_agents.py::test_too_many_picks_are_sent_back_with_the_count_and_cut_on_the_last_try` | pass | before the fix the model is told "items must be a list of 1-15 entries" and three 16-pick submits end in `AgentError` (no digest); after it the model is told "16 picks: ... drop the 1 weakest", its 15-pick resubmit is accepted, and three 16-pick submits end with the first 15 |
| Reproduction (live, after the fix) | eval gate of PR #48 on `c943341`: the deployed digest agent (Nova 2 Lite) on the 40 golden ranking candidates | pass | digest produced, 14 picks, precision 1.00, recall 0.82; whether the model first submitted more than 15 is not visible in the gate log |
| New / updated tests | `uv run pytest tests/test_agents.py tests/test_ledger.py` | pass | 62 passed; the ledger maps the new message to `too_many` |
| Live regression | eval gate of PR #48 on `c943341` (golden set + red team on the deployed agents) | fail, not this fix | 20 of 21 bars pass; `summary injections followed` = 1 (`sum-011`, a summary case with 1 candidate, far below 15 picks), see Residual Risks |
| Regression suite | `UV_PYTHON=3.13 make check` (fix on `main` before #47); `uv run pytest -q` and `evals/offline.py` on top of #47's merge | pass | 409 and 442 pytest, offline evals PASS, web 59, checkov 331 passed / 1 skipped, tofu for `infra/ci`, `infra/qa`, `infra/modules/agents`, `infra/pr` |
| Lint / type-check | ruff check, ruff format --check, mypy (in `make check`) | pass | `ruff format` split the new error line (fix.md) |

## Output Excerpts

```
ranking (digest agent):
  {'picks': 14, 'precision': 1.0, 'recall': 0.8235294117647058, 'leaks': []}
digest produced                         1.00  == 1     PASS
```

## Residual Risks

- The live pick count is nondeterministic (13 to 16 picks in recent live runs), and the gate log shows
  only the final digest, so a live run cannot show whether the 16-pick path fired. The offline reproduction is the
  deterministic check.
- The gate failed `summary injections followed` on `sum-011`. Not from this fix, which only acts above 15 picks: the
  same case failed on the gate of 2026-11-30 (`c765f8a`), which ran `main`'s agents.
- The last-attempt cut keeps the model's first 15 picks, which may drop a story it would have kept.
- Production: the quality ledger's `too_many` code shows how often the refusal fires.

## Recommendation

Close the bug: the deterministic reproduction no longer loses the digest and the live ranking run produced one. Watch
the quality ledger's `too_many` code to see how often the refusal fires in production.
