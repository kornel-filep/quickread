# Bug Verification: GitHub deploy cannot assume the AWS role

- **Slug**: oidc-immutable-subject
- **Tested**: 2026-11-26
- **Assessment**: ./assessment.md
- **Fix**: ./fix.md
- **Result**: verified

## Summary

After applying the fixed trust policy, a manual `check` run on main signed in to AWS and deployed.

## Checks Performed

| Check | Command / Action | Result | Notes |
|-------|------------------|--------|-------|
| Reproduction (post-fix) | `gh workflow run check.yml --ref main` (run 45843347373) | pass | `deploy` assumed the role, `Apply complete! 0 added, 4 changed, 0 destroyed` |
| New / updated tests | `tofu test` in `infra/ci` | pass | 1 passed |
| Regression suite | `make check` (CI `check` job) | pass | |
| Live site after the CI deploy | `curl` index and `/api/digests` | pass | 200 and 401 (sign-in required) |

## Residual Risks

- A repo transfer changes the ids in the subject; the comment in `infra/ci/main.tf` shows how to look it up.

## Recommendation

Close the bug — verified end-to-end.
