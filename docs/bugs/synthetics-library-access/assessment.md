# Bug Assessment: deploy cannot create the sign-in canary

- **Slug**: synthetics-library-access
- **Created**: 2026-11-26
- **Source**: pasted text (GitHub Actions deploy run 45895440901, after PR #17 merged)
- **Verdict**: valid
- **Severity**: high

## Report (verbatim or summarized)

> aws_synthetics_canary.web: CREATE_FAILED: "Your access has been denied by S3, please make sure your request
> credentials have permission to GetObjectVersion for aws-synthetics-library-eu-central-1/v1-0/pythonSeleniumLibrary.zip"
> (Service: AWSLambda, Status Code: 403)

## Symptom

The deploy on merge of PR #17 applies everything except `aws_synthetics_canary.web`, which ends in ERROR. Main's deploy
is red, which blocks the next merges. Expected: the canary is created and the deploy is green.

## Reproduction

1. Apply `infra/` with the deploy role `github-deploy-quickread` (as applied from `infra/ci` at c55f552).
2. Synthetics calls Lambda to build the canary; Lambda reads AWS's runtime library object with the caller's credentials.
3. S3 refuses `GetObjectVersion` on `aws-synthetics-library-eu-central-1`.

## Suspected Code Paths

- `infra/ci/main.tf` `SyntheticsAccount` / `SyntheticsRuntimeLayers`: carry part of AWS's `CloudWatchSyntheticsFullAccess`,
  but not its `s3:GetObjectVersion` on `arn:aws:s3:::aws-synthetics-library-*` nor its `kms:Decrypt` via S3.
- `infra/quality.tf` `aws_synthetics_canary.web`: the resource that fails (no change needed).

## Root Cause Hypothesis

The deploy role lacks read access to AWS's Synthetics library bucket, which `CreateCanary` uses with the caller's rights.
Confidence: high (the error names the action and bucket).

## Proposed Remediation

**Preferred**: per the lesson in `transaction-search-log-group`, take the rest of the creation-time rights from
`CloudWatchSyntheticsFullAccess` in one go: a `SyntheticsLibrary` statement with `s3:GetObject` and `s3:GetObjectVersion`
on `arn:aws:s3:::aws-synthetics-library-*`, plus `kms:Decrypt` on keys only via `s3.<region>.amazonaws.com` (the
managed policy's condition). The canary in ERROR is tainted, so the next apply replaces it; delete it by hand if not.

**Files likely to change**:
- `infra/ci/main.tf`
- `infra/ci/tests/ci.tftest.hcl`

**Tests to add or update**:
- ci plan test: a statement allows `s3:GetObjectVersion` on the Synthetics library bucket; `kms:Decrypt` only with `kms:ViaService`.

## Risks & Considerations

- Read-only access to an AWS-owned public library bucket; no data of ours. KMS decrypt is limited to S3 calls.
- Kornel must re-apply `infra/ci` from the Mac before the deploy is re-run.

## Open Questions

- None.
