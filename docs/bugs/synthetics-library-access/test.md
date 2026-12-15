# Bug Verification: deploy cannot create the sign-in canary

- **Slug**: synthetics-library-access
- **Tested**: 2026-11-26
- **Assessment**: ./assessment.md
- **Fix**: ./fix.md
- **Result**: verified

## Summary

After re-applying `infra/ci` with the Synthetics library read (PR #21), the deploy on main replaced the failed canary,
and its first run passed.

## Checks Performed

| Check | Command / Action | Result | Notes |
|-------|------------------|--------|-------|
| Reproduction (post-fix) | CI deploy on the merge of PR #21 (run 45897486796) | pass | `check` and `deploy` green; the ERROR canary was replaced without a manual delete |
| Canary | `aws synthetics get-canary-runs --name quickread-web` | pass | RUNNING; first run 21:28 UTC PASSED |
| SLOs | `aws application-signals list-service-level-objectives` | pass | quickread-sign-in, quickread-web-availability, quickread-digest-faithful |
| Judge | `aws lambda invoke --function-name quickread-judge --payload '{}'` | pass | scored 2026-11-26: 5 judged, faithfulness 1.0, numbers in source 1.0 |
| Alarms | `aws cloudwatch describe-alarms --alarm-name-prefix quickread-` | pass | all 9 OK |
| New / updated tests | `tofu test` in `infra/ci` | pass | fails without the fix |
| Regression suite | `make check` (CI `check` job) | pass | |

## Residual Risks

- Canary log group retention is set by hand (30 days, done); a recreated canary gets a new log group, so rerun the
  loop in `infra/README.md` after any canary replacement.

## Recommendation

Close the bug — verified end-to-end.
