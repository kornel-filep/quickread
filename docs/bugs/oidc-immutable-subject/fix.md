# Bug Fix: GitHub deploy cannot assume the AWS role

- **Slug**: oidc-immutable-subject
- **Fixed**: 2026-11-26
- **Assessment**: ./assessment.md
- **Status**: applied

## Summary

The deploy role's trust policy now expects the repository's immutable OIDC subject.

## Changes

| File | Change | Notes |
|------|--------|-------|
| `infra/ci/main.tf` | modified | `sub` condition = `repo:kornel-filep@28757957/quickread@1472833255:ref:refs/heads/main`, comment with the `gh api` lookup |
| `infra/ci/tests/ci.tftest.hcl` | modified test | trust-policy assertion uses the same subject |

## Tests Added or Updated

- `infra/ci/tests/ci.tftest.hcl` run "plan" — only main of this repo (by immutable subject) may assume the role.

## Local Verification

- `tofu test` in `infra/ci` → 1 passed; `tofu apply` in `infra/ci` → 1 changed (trust policy).

## Deviations from Assessment

None.

## Follow-ups

- None.
