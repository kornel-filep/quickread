# Bug Verification: deploy cannot turn on Transaction Search

- **Slug**: transaction-search-log-group
- **Tested**: 2026-11-26
- **Assessment**: ./assessment.md
- **Fix**: ./fix.md
- **Result**: verified

## Summary

After re-applying `infra/ci` with the full prerequisite set (PR #12), the deploy on main applied
`aws_xray_trace_segment_destination`, and Transaction Search is on.

## Checks Performed

| Check | Command / Action | Result | Notes |
|-------|------------------|--------|-------|
| Reproduction (post-fix) | CI deploy on the merge of PR #12 (run 45863174453) | pass | `check` and `deploy` green |
| Live setting | `aws xray get-trace-segment-destination --region eu-central-1` | pass | `CloudWatchLogs`, `ACTIVE` |
| Spans arrive | Logs Insights on `aws/spans` after invoking `quickread-daily` | pass | Lambda segment and ADOT handler span share one trace id |
| New / updated tests | `tofu test` in `infra/ci` | pass | |
| Regression suite | `make check` (CI `check` job) | pass | |

## Residual Risks

- AWS may add prerequisites to Transaction Search later; the deploy would then fail with a named AccessDenied, and
  `infra/README.md` says to re-apply `infra/ci`.

## Recommendation

Close the bug — verified end-to-end.
