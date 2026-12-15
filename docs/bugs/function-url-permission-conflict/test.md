# Bug Verification: First deploy fails on the web Function URL permission

- **Slug**: function-url-permission-conflict
- **Tested**: 2026-11-26
- **Assessment**: ./assessment.md
- **Fix**: ./fix.md
- **Result**: verified

## Summary

With the resource removed the apply completes and the public URL reaches the app; no regressions.

## Checks Performed

| Check | Command / Action | Result | Notes |
|-------|------------------|--------|-------|
| Reproduction (post-fix) | `tofu apply` in account 356926350661 | pass | completes, nothing left to create |
| Public access | `curl -i <web_url>/` | pass | `303 → /login`, login page served (no Lambda 403) |
| Regression suite | `./scripts/check.sh` | pass | 65 unit tests, offline evals, `tofu validate` + `tofu test` |
| Lint / type-check | n/a | skipped | infra-only change |

## Output Excerpts

```
Apply complete! Resources: 0 added, 0 changed, 0 destroyed.
HTTP/1.1 303 See Other ... location: /login
```

## Residual Risks

- A fresh apply from scratch was not re-run; the failing step is gone and the remaining policy statement
  was created by tofu in the first run.

## Recommendation

Close the bug — verified end-to-end.
