# Bug Fix: QA runs with the guardrail on fail before any eval

- **Slug**: qa-guardrail-lookup-denied
- **Fixed**: 2026-11-30
- **Assessment**: ./assessment.md
- **Status**: applied

## Summary

The QA CodeBuild role now has `bedrock:ListGuardrails` on `*`, the only resource AWS authorizes that call against, so
`scripts/qa_run.sh` can find the guardrail named `quickread` when a run has the guardrail on.

## Changes

| File | Change | Notes |
|------|--------|-------|
| `infra/qa/main.tf` | modified | `ListGuardrails` statement: `guardrail/*` to `*`, with the reason on the line |
| `infra/qa/main.tf` | added checkov skip | `CKV_AWS_356` on this one policy document only, reason on the line |
| `infra/qa/tests/plan.tftest.hcl` | added assert | the CodeBuild policy grants `ListGuardrails` on exactly `*` |

## Diff Highlights (optional)

```hcl
actions   = ["bedrock:ListGuardrails"] # finds the deployed guardrail by name (as the deploy role does)
resources = ["*"]                      # ListGuardrails takes no resource ARN; a guardrail/* scope is always denied
```

## Tests Added or Updated

- `infra/qa/tests/plan.tftest.hcl` run `plan` — "a run can look the guardrail up by name: ListGuardrails is only
  authorized on *". Fails on the old `guardrail/*` scope (checked by reverting the line), passes on the fix.

## Local Verification

- Commands run: `tofu fmt -check`, `tofu validate`, `tofu test` in `infra/qa` → pass (1 run, 0 failed);
  with the old scope restored → the new assert fails.
- `UV_PYTHON=3.13 make check` → exit 0 (pytest 311 passed, web 40 passed, checkov 301 passed / 1 skipped, tofu tests
  pass). shellcheck and tflint are not installed locally; CI runs them. (`UV_PYTHON=3.13` because checkov's pycares
  dependency does not build on this Mac's default Python 3.15.)
- Manual checks: the deployed role policy matched the code before the fix (`aws iam get-role-policy`).

## Deviations from Assessment

- checkov `CKV_AWS_356` ("`*` as resource for restrictable actions") flags the new statement: its action list counts
  ListGuardrails as restrictable, but AWS denies it on any guardrail ARN (this incident). The skip is inline on
  `data.aws_iam_policy_document.codebuild`, not in `.checkov.yaml` as CLAUDE.md prefers, because a config skip is
  global and would stop the check for every other policy in `infra/`. The plan-test assert pins `*` to ListGuardrails.

## Follow-ups

- Apply happens through the deploy job on merge (`.github/workflows/check.yml`, step "apply the QA dashboard"), then
  rerun the failed eval with the same settings to verify (`/speckit-bug-test`).
