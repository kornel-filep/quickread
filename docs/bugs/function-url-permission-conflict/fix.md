# Bug Fix: First deploy fails on the web Function URL permission

- **Slug**: function-url-permission-conflict
- **Fixed**: 2026-11-26
- **Assessment**: ./assessment.md
- **Status**: applied

## Summary

Removed `aws_lambda_permission.web_url`: Lambda now writes the `FunctionURLAllowPublicAccess` statement
itself when a `NONE`-auth Function URL is created, so declaring it again conflicts.

## Changes

| File | Change | Notes |
|------|--------|-------|
| `infra/main.tf` | removed | `aws_lambda_permission.web_url`; one-line comment on why |

## Tests Added or Updated

- None: the mocked `tofu test` cannot observe AWS-side policy writes. Verified live (see test.md).

## Local Verification

- Commands run: `tofu apply` → `Apply complete! Resources: 0 added, 0 changed, 0 destroyed.`; `./scripts/check.sh` → pass

## Deviations from Assessment

None.

## Follow-ups

- None.
