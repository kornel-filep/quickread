# Bug Verification: Digest agent picks only 2 of 40 candidates

- **Slug**: digest-too-few-picks
- **Tested**: 2026-11-30
- **Assessment**: ./assessment.md
- **Fix**: ./fix.md
- **Result**: verified

## Summary

Replaying the exact 2026-11-30 input (40 candidates, 13 topics, taken from the AgentCore runtime log) no longer gives a
2-story digest: 6-9 picks over 5-6 topics. The first deployed version could still fall back to the keyword list after a
retry. The follow-up fix (fix.md) closes that, and 4 replays with it all produced a digest. No regressions.

## Checks Performed

| Check | Command / Action | Result | Notes |
|-------|------------------|--------|-------|
| Reproduction on the deployed runtime (f95c62e) | `invoke_agent_runtime` with the day's candidates and topics, 2 runs | partial | run 1: floor fired at 3, then 9 picks over 6 topics; run 2: floor fired at 3, then 2 unknown-URL submits, so no digest (the follow-up fixes this) |
| Reproduction with the follow-up | `agents.run_digest_agent` against Bedrock (Nova 2 Lite, production guardrail l6d4xychnj41), 4 runs | pass | 7, 6, 8, 6 picks over 5-6 topics; the floor fired once on every run; no errors |
| New / updated tests | `pytest tests/test_agents.py::test_short_digest_is_sent_back_until_the_last_try` | pass | short submit sent back; last try keeps it; short digest survives two later invalid submits |
| Live golden ranking eval (first version) | `make eval-live ARGS="--only ranking"` ×3 | pass | 12 picks, precision 1.00, recall 0.71 each run |
| Regression suite + lint/type/infra | `UV_PYTHON=3.13 make check` | pass | 313 pytest, offline evals, web, checkov, tofu; shellcheck/tflint not installed locally (CI runs them) |

## Output Excerpts

```
run 1: picks=7 submits=[["only 3 picks: pick at least 5 of today's 40 candidates ..."], []] error=None
run 2: picks=6 ...  run 3: picks=8 ...  run 4: picks=6 ...
```

## Residual Risks

- Nova 2 Lite's first submit is still short most days (3 picks in 6 of 6 replays), so each run pays one extra model round of about 5-10 s.
- No production daily run has gone through the fix yet. The next one is 2026-12-01 07:00 Europe/Budapest: check
  `DigestItems` in the EMF line and the `too_few` ledger code.

## Recommendation

Close the bug once the follow-up is deployed and the next daily digest has 5 or more stories.
