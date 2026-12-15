# Bug Assessment: QA runs with the guardrail on fail before any eval

- **Slug**: qa-guardrail-lookup-denied
- **Created**: 2026-11-30
- **Source**: pasted text (CodeBuild log `/aws/codebuild/quickread-qa-evals`, stream `c49d9780-10f0-400d-81b5-62b63d7fdfaf`)
- **Verdict**: valid
- **Severity**: high

## Report (verbatim or summarized)

QA dashboard run `c49d9780` (2026-11-30 07:50 UTC, commit abb0260; suites chats, ranking, summaries, podcasts, dedup,
recall, guardrail, redteam; model claude-haiku-5-5, judge claude-sonnet-5-5, guardrail on) failed after about a minute
and wrote no reports. The build log ends with:

> aws: [ERROR]: An error occurred (AccessDeniedException) when calling the ListGuardrails operation: User:
> arn:aws:sts::356926350661:assumed-role/quickread-qa-evals/AWSCodeBuild-c49d9780-... is not authorized to perform:
> bedrock:ListGuardrails because no identity-based policy allows the bedrock:ListGuardrails action

## Symptom

Every QA run started with "guardrail on" exits 1 in `scripts/qa_run.sh` before any eval runs. Expected: the script finds
the deployed guardrail named `quickread` and runs the chosen evals against it. The only earlier run (2026-11-27,
`57442adf`) had the guardrail off, so this path never ran before.

## Reproduction

1. Open quickread-qa.kfilep.me and start a run with the guardrail switched on (any suites).
2. The CodeBuild build `quickread-qa-evals` fails in BUILD with the AccessDeniedException above.

## Suspected Code Paths

- `infra/qa/main.tf` (data `aws_iam_policy_document.codebuild`, the `bedrock:ListGuardrails` statement) — scoped to
  `arn:aws:bedrock:eu-central-1:<account>:guardrail/*`.
- `scripts/qa_run.sh` (the `GUARDRAIL = on` block) — calls `aws bedrock list-guardrails` and exits 1 on failure.
- `infra/ci/main.tf` statement `FindGuardrail` — the same lookup for the deploy job, already granted on `Resource = "*"`
  with the comment "ListGuardrails takes no resource ARN".

## Root Cause Hypothesis

`ListGuardrails` called without a guardrail identifier is authorized against `*`, not a guardrail ARN, so a statement
limited to `guardrail/*` never matches it. The deployed role policy (checked with `aws iam get-role-policy`) matches
the code exactly. Confidence: high (the CI role hit the same rule and was fixed with `*`).

## Proposed Remediation

**Preferred**: grant `bedrock:ListGuardrails` on `["*"]` in the CodeBuild policy of `infra/qa/main.tf`, with the same
one-line reason as the CI role. The action only lists guardrail names and ids; using one still needs
`bedrock:ApplyGuardrail`, which stays scoped. Apply the `infra/qa` stack.

**Alternatives**:
- Pass the guardrail id into the CodeBuild project as an environment variable from the main stack. More wiring, and
  `infra/qa` deliberately finds the main stack's resources by name, not state.

**Files likely to change**:
- `infra/qa/main.tf`
- `infra/qa/tests/plan.tftest.hcl`

**Tests to add or update**:
- A plan-test assert that the CodeBuild policy grants `bedrock:ListGuardrails` on `*` (the only form AWS accepts).
- Rerun the failed eval from the QA dashboard with the same settings.

## Risks & Considerations

- `*` on a list action is a slight widening; it reveals guardrail names in the account, nothing else.
- Later steps of a guardrail-on run with Claude models have never run in CodeBuild either (Anthropic key from
  `quickread/anthropic`, outbound HTTPS); the rerun is the check for those.

## Open Questions

- None.
