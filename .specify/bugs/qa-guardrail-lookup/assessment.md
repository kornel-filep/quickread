# Bug Assessment: QA dashboard runs with the guardrail on fail at the guardrail lookup

- **Slug**: qa-guardrail-lookup
- **Created**: 2026-11-30
- **Source**: pasted text (owner: "I scheduled an eval today and see it failed"; QA run c49d9780, screenshot)
- **Verdict**: valid
- **Severity**: medium

## Report (verbatim or summarized)

The QA dashboard run c49d9780 (2026-11-30 08:50 Europe/Budapest, all 8 live suites, model claude-haiku-5-5, judge
claude-sonnet-5-5, guardrail on, commit abb0260) failed after 1 minute and wrote no results. CodeBuild log
`/aws/codebuild/quickread-qa-evals`, stream `c49d9780-…`:

> AccessDeniedException … not authorized to perform: bedrock:ListGuardrails because no identity-based policy allows the
> bedrock:ListGuardrails action

The only earlier run (57442adf, 2026-11-27) succeeded with `GUARDRAIL=off`.

## Symptom

Every QA run with the guardrail switched on exits before any eval runs. Expected: the run finds the deployed guardrail
named `quickread` and evaluates with it.

## Reproduction

1. On the QA dashboard, start a run with the guardrail on (any suites, any model).
2. `scripts/qa_run.sh` calls `aws bedrock list-guardrails` under the `quickread-qa-evals` role.
3. IAM denies it; the script exits 1 before `evals/live.py` starts.

## Suspected Code Paths

- `infra/qa/main.tf:data.aws_iam_policy_document.codebuild`: the `bedrock:ListGuardrails` statement is scoped to
  `arn:aws:bedrock:<region>:<account>:guardrail/*`. ListGuardrails supports no resource-level permissions, so only
  `Resource "*"` allows it. The deploy role already does this (`infra/ci/main.tf`, Sid `FindGuardrail`).
- `scripts/qa_run.sh` (the caller) is correct.

## Root Cause Hypothesis

The QA role's ListGuardrails grant uses a resource ARN that IAM never matches for this action. Confidence: high. The
live role policy shows the scoped ARN, and the error names exactly that action.

## Proposed Remediation

**Preferred**: set that statement's resources to `["*"]` (list-only action, no data access), and add a plan assertion in
`infra/qa/tests/plan.tftest.hcl` so the scope cannot regress. CI applies the QA stack on merge.

**Files likely to change**:
- `infra/qa/main.tf`
- `infra/qa/tests/plan.tftest.hcl`

**Tests to add or update**:
- tofu plan test: every codebuild statement that grants `bedrock:ListGuardrails` has resources `["*"]`.

## Risks & Considerations

- `ListGuardrails` on `*` only lists guardrail names and ids in the account; it grants no apply/update rights.
- checkov may flag a `*` resource; it is a non-restrictable list action.

## Open Questions

- None.
