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
| `infra/ci/main.tf` | modified | third pass (PR #12): the deploy after #11 then failed on `application-signals:StartDiscovery`. Added the rest of AWS's prerequisites: `TransactionSearchAppSignals`, `AppSignalsServiceLinkedRole` (create/get only that service-linked role), `AppSignalsCloudTrailChannel` |
| `infra/ci/tests/ci.tftest.hcl` | modified test | IAM rule allows the Application Signals service-linked role (create/get only); asserts StartDiscovery |

## Tests Added or Updated

- `infra/ci/tests/ci.tftest.hcl`: fails without the fix ("the deploy role must be able to create the aws/spans log group"), passes with it.

## Lesson

Take an account-level feature's permissions from its AWS prerequisites page in one go, all of it (PR #11 took only the log and X-Ray part and missed the Application Signals part), not from one AccessDenied at a time.
