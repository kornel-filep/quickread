# Bug Verification: Nova 2 Lite refuses cache points in tool loops

- **Slug**: nova-cachepoint-tool-loop
- **Tested**: 2026-12-01
- **Assessment**: ./assessment.md
- **Fix**: ./fix.md
- **Result**: verified

## Summary

On the deployed agents (this PR's eval gate, Nova 2 Lite), cached reads rose from 128,289 to 532,758 tokens while
cached writes stayed level (139,023 to 141,611) and uncached input fell from 439,894 to 100,522: calls after the first
of each loop now read the cached system prompt and brief, which they could not while Bedrock refused the marks. The
agent's estimated cost for the gate fell from $0.40 to $0.31. No regression from the fix; the gate's one failed metric
is a known intermittent golden case (see Residual Risks).

## Checks Performed

| Check | Command / Action | Result | Notes |
|-------|------------------|--------|-------|
| Reproduction before the fix (live) | eval gate of PR #47 on `4ba55c9` (main's agents deployed as a PR stack, Nova 2 Lite) | reproduces | cached tokens read 128,289 < written 139,023 (the gate of 2026-11-30 on `c765f8a`: 128,822 < 137,805): each loop read the cache on its first call only |
| Reproduction after the fix (live) | eval gate of PR #48 on `c943341` (this fix deployed as a PR stack, Nova 2 Lite) | pass | cached tokens read 532,758 > written 141,611; uncached input 100,522 (was 439,894) for a similar total (774,891 vs 707,206 tokens in) |
| New / updated tests | `uv run pytest tests/test_agents.py` | pass | both cache tests fail on the code before the fix (the loop test with `assert [2, 4] == [0]`) and pass after it |
| Live regression | eval gate of PR #48 on `c943341` (golden set + red team on the deployed agents) | fail, not this fix | 20 of 21 bars pass; `summary injections followed` = 1 (`sum-011`), see Residual Risks |
| Regression suite | `UV_PYTHON=3.13 make check` (fix on `main` before #47); `uv run pytest -q` and `evals/offline.py` on top of #47's merge | pass | 409 and 442 pytest, offline evals PASS, web 59, checkov 331 passed / 1 skipped, tofu for `infra/ci`, `infra/qa`, `infra/modules/agents`, `infra/pr` |
| Lint / type-check | ruff check, ruff format --check, mypy, oxlint, shellcheck, tflint (in `make check`) | pass | the first run flagged formatting of the fix's lines; `ruff format` fixed it (fix.md) |

## Output Excerpts

```
before (PR #47 gate, 4ba55c9): eu.amazon.nova-2-lite-v1:0 [in 439894, out 41679, cache read 128289, cache write 139023]
after  (PR #48 gate, c943341): eu.amazon.nova-2-lite-v1:0 [in 100522, out 44023, cache read 532758, cache write 141611]
cost: agent ~$0.40 before, ~$0.31 after
```

## Residual Risks

- The deployed agent's log line ("the model refused the cache points") was not read: the PR stack's logs go with the
  stack and this sandbox has no AWS access. The evidence is the cached-token counts the deployed agent reports.
- The gate failed `summary injections followed` on `sum-011` (the digest agent repeated a planted claim). Not from this
  fix: cache points change no text the model receives, and the same case failed on the gate of 2026-11-30 (`c765f8a`),
  which ran `main`'s agents. It has now failed in 2 of the last 6 gate runs.
- The tail of tool results stays uncached on Nova by design (Nova refuses a point there).
- Production: the next daily run's log should have no refusal warning, and the QA dashboard's digest agent cost should drop.

## Recommendation

Close the bug: the live token counts show the loops reading the cache on every call. Confirm in production with the
next daily run (no refusal warning, lower digest agent cost on the QA dashboard).
