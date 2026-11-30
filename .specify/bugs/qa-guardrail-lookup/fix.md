# Bug Fix: QA dashboard runs with the guardrail on fail at the guardrail lookup

- **Slug**: qa-guardrail-lookup
- **Fixed**: 2026-11-30
- **Assessment**: ./assessment.md
- **Status**: applied

## Summary

The QA CodeBuild role's `bedrock:ListGuardrails` grant now uses `Resource "*"`, the only form IAM accepts for that
action, as the deploy role already does.

## Changes

| File | Change | Notes |
|------|--------|-------|
| `infra/qa/main.tf` | modified | ListGuardrails resources `["*"]`, comment says why |
| `infra/qa/tests/plan.tftest.hcl` | added assert | ListGuardrails is granted on `*` only |

## Tests Added or Updated

- `infra/qa/tests/plan.tftest.hcl` run `plan`: the new assertion fails with the old scoped ARN, passes with `*`.

## Local Verification

- `tofu test` in `infra/qa` → 1 passed. With the old ARN put back → assertion failed (checked, then restored).

## Deviations from Assessment

None.

## Follow-ups

- After the CI deploy, re-run a QA dashboard run with the guardrail on (bug-test step).
