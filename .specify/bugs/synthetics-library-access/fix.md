# Bug Fix: deploy cannot create the sign-in canary

- **Slug**: synthetics-library-access
- **Fixed**: 2026-11-26
- **Assessment**: ./assessment.md
- **Status**: applied

## Summary

The deploy role may read AWS's Synthetics runtime library, which `CreateCanary` reads with the caller's rights.

## Changes

| File | Change | Notes |
|------|--------|-------|
| `infra/ci/main.tf` | modified | new `SyntheticsLibrary` (`s3:GetObject`, `s3:GetObjectVersion` on `arn:aws:s3:::aws-synthetics-library-*`) and `SyntheticsLibraryKms` (`kms:Decrypt` only via `s3.<region>.amazonaws.com`), the remaining creation-time rights of `CloudWatchSyntheticsFullAccess` |
| `infra/ci/tests/ci.tftest.hcl` | modified test | asserts the library read; asserts every `kms:Decrypt` is limited to S3 |

## Tests Added or Updated

- `infra/ci/tests/ci.tftest.hcl`: fails without the fix ("the deploy role must be able to read the Synthetics runtime library"), passes with it.

## Deviations from Assessment

None.

## Follow-ups

- Re-apply `infra/ci` from the Mac before re-running the deploy. If the ERROR canary is not replaced, delete
  `quickread-web` by hand (`aws synthetics delete-canary --name quickread-web --delete-lambda`).

## Lesson

`research.md` R1 took Synthetics' account-level and layer rights from `CloudWatchSyntheticsFullAccess` but missed the
library bucket read, because it reads an AWS-owned bucket, not one of ours. When copying a managed policy, diff it
statement by statement.
