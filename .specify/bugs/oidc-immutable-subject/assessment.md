# Bug Assessment: GitHub deploy cannot assume the AWS role

- **Slug**: oidc-immutable-subject
- **Created**: 2026-11-26
- **Source**: pasted text (first deploy run, https://github.com/kornel-filep/quickread/actions/runs/45842477113)
- **Verdict**: valid
- **Severity**: high (no deploy from GitHub works)

## Report

`configure-aws-credentials`: "Could not assume role with OIDC: Not authorized to perform sts:AssumeRoleWithWebIdentity".

## Symptom

The `deploy` job fails at sign-in. Expected: it assumes `github-deploy-quickread`.

## Reproduction

1. Bootstrap `infra/ci/`, set `AWS_ROLE_ARN` and `TFVARS`.
2. Run the `check` workflow on `main`; `deploy` fails at "Assuming role with OIDC".

## Suspected Code Paths

- `infra/ci/main.tf` `aws_iam_role.deploy` trust condition on `token.actions.githubusercontent.com:sub`.

## Root Cause Hypothesis

The repository uses GitHub's immutable subject claim:
`gh api repos/kornel-filep/quickread/actions/oidc/customization/sub` returns
`"use_immutable_subject": true, "sub_claim_prefix": "repo:kornel-filep@28757957/quickread@1472833255"`.
The token's `sub` is `repo:kornel-filep@28757957/quickread@1472833255:ref:refs/heads/main`, not the
classic `repo:kornel-filep/quickread:ref:refs/heads/main` the trust policy expects. Confidence: high.

## Proposed Remediation

**Preferred**: match the immutable subject exactly in the trust policy and the plan test. It also stays
correct if the owner or repo is renamed and a new one takes the old name.

**Files likely to change**: `infra/ci/main.tf`, `infra/ci/tests/ci.tftest.hcl`

**Tests to add or update**: the trust-policy assertion in `ci.tftest.hcl`; live: a deploy run assumes the role.

## Risks & Considerations

- If the repo is transferred, the ids in the subject change and the condition must be updated.
