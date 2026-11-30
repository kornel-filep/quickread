# Bug Verification: QA runs with the guardrail on fail before any eval

- **Slug**: qa-guardrail-lookup-denied
- **Tested**: 2026-11-30
- **Assessment**: ./assessment.md
- **Fix**: ./fix.md
- **Result**: verified

## Summary

After PR #35 merged and the deploy job applied `infra/qa`, the failed run was repeated with the same settings. The
guardrail lookup succeeded, every eval ran, and the run wrote its report and ledger records. The run still ends
"Failed" because two evals missed their bars; those are eval results, not this bug (see Residual Risks).

## Checks Performed

| Check | Command / Action | Result | Notes |
|-------|------------------|--------|-------|
| Live policy | `aws iam get-role-policy --role-name quickread-qa-evals ...` | pass | `bedrock:ListGuardrails` on `*` |
| Reproduction (post-fix) | `aws codebuild start-build` with SUITES=chats,ranking,summaries,podcasts,dedup,recall,guardrail,redteam, MODEL_ID=claude-haiku-5-5, JUDGE_MODEL_ID=claude-sonnet-5-5, GUARDRAIL=on (build `3b0b558b`, commit 5068d73) | pass | no AccessDenied; 5 min run; `runs/3b0b558b.../live.json` in S3; ledger golden_live and redteam written |
| New / updated tests | `tofu test` in `infra/qa` | pass | the new assert fails on the old scope |
| Regression suite | `UV_PYTHON=3.13 make check`; PR #35 CI `check` | pass | pytest 311, web 40, tofu tests, checkov 301 passed / 1 skipped |
| Lint / type-check | ruff, mypy, oxlint (in make check); shellcheck, tflint in CI | pass | |

## Output Excerpts

```
== live evals: chats,ranking,summaries,podcasts,dedup,recall,guardrail,redteam (model claude-haiku-5-5, judge claude-sonnet-5-5, guardrail on)
podcasts produced                       0.26  >= 0.95  FAIL
guardrail flags injections              0.75  >= 0.8   FAIL
live evals: FAIL
ledger golden_live: written
ledger redteam: written
```

## Residual Risks

- `guardrail flags injections` 0.75 < 0.80 is the known guardrail miss (specs/014 tasks.md, baseline 0.75); any QA run
  with the guardrail suite fails on it until the bar or the guardrail changes.
- `podcasts produced` 0.26 with claude-haiku-5-5 (baseline 0.96 with Nova 2 Lite): 17 of 23 podcasts were rejected by
  the guardrail's contextual grounding check (segment scores 0.0 to 0.68), while the judge rated the produced ones
  fully faithful. A model-specific quality finding for the optional Claude provider, not this bug.

## Recommendation

Close the bug: the QA run executes end to end with the guardrail on. Track the Claude podcast grounding result
separately.
