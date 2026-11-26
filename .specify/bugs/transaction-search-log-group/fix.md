# Bug Fix: deploy cannot turn on Transaction Search

- **Slug**: transaction-search-log-group
- **Fixed**: 2026-11-26
- **Assessment**: ./assessment.md
- **Status**: applied

## Summary

The deploy role may create the two log groups that X-Ray creates when Transaction Search is turned on.

## Changes

| File | Change | Notes |
|------|--------|-------|
| `infra/ci/main.tf` | modified | new statement `TransactionSearchLogGroups`: `logs:CreateLogGroup` on `aws/spans` and `/aws/application-signals/data` only |
| `infra/ci/tests/ci.tftest.hcl` | modified test | asserts a statement allows `logs:CreateLogGroup` on `aws/spans` |

## Tests Added or Updated

- `infra/ci/tests/ci.tftest.hcl`: fails without the fix ("the deploy role must be able to create the aws/spans log group"), passes with it.
