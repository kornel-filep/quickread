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
| `infra/ci/main.tf` | modified | new statement `TransactionSearchLogGroups`: `logs:CreateLogGroup` on `aws/spans` and `/aws/application-signals/data` only (PR #10) |
| `infra/ci/main.tf` | modified | second pass (PR #11): the deploy after #10 then failed on `logs:PutRetentionPolicy`. The statement now carries AWS's documented set (`CreateLogGroup`, `CreateLogStream`, `PutRetentionPolicy`, on the groups and their streams), and `AccountObservabilitySettings` adds `xray:GetIndexingRules`/`UpdateIndexingRule` |
| `infra/ci/tests/ci.tftest.hcl` | modified test | asserts one statement allows all three log actions on `aws/spans` |

## Tests Added or Updated

- `infra/ci/tests/ci.tftest.hcl`: fails without the fix ("the deploy role must be able to create the aws/spans log group"), passes with it.

## Lesson

Take an account-level feature's permissions from its AWS prerequisites page in one go, not from one AccessDenied at a time.
