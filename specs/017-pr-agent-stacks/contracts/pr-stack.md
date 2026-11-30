# Contract: pull-request agent stacks

## `scripts/pr_stack.sh`

Needs AWS credentials (the PR role in CI, Kornel's profile locally) and `tofu`. Region eu-central-1.

| command | does | exit |
|---|---|---|
| `pr_stack.sh up <N>` | `tofu init` with key `quickread/pr/<N>.tfstate`, `apply -var pr=<N>` (lock timeout 10 min), writes `build/pr-stack.json` | non-zero on any failure |
| `pr_stack.sh down <N>` | `destroy` if the state exists, delete the runtime's log groups for `<N>`, delete the state object | non-zero if destroy fails (state kept for the sweeper) |
| `pr_stack.sh sweep` | stale locks, then `down` for states older than `SWEEP_HOURS` (default 2), orphaned runtime log groups, tagged leftovers | non-zero when anything could not be destroyed or a tagged resource has no state |

`up` needs `build/agent.zip` (`make build`) and builds `build/articles.zip` itself; `down` and `sweep` need no build.

## Workflow `.github/workflows/pr-agent.yml`

| job | when | steps |
|---|---|---|
| `eval-gate` | `pull_request` opened, synchronize, reopened, ready_for_review; not draft; `vars.AWS_EVALS_ROLE_ARN` set; AI-relevant paths | build, `up`, `evals/live.py --stack build/pr-stack.json --report build/eval-report.json` (40 min limit), `evals/gate.py`, ledger (`golden_pr`, `redteam`, source `pr`), artifact, summary with cost and lifetime, `down` (`if: always()`) |
| `destroy` | `pull_request` closed | `down <N>` |
| `sweep` | hourly schedule on main, manual run | `sweep` |

- Concurrency: `pr-agent-<PR number>` (`sweep` for the schedule), `cancel-in-progress: true`.
- AI-relevant paths: `^(quickread/|evals/|main\.py$|pyproject\.toml$|uv\.lock$|\.github/workflows/|infra/modules/|infra/pr/|scripts/pr_stack\.sh$|scripts/build\.sh$)`.
  Otherwise the steps are skipped and the job passes (as in specs/014).
- The job name stays `eval-gate` (the `CLAUDE.md` merge rule).

## PR identity `github-evals-quickread` (infra/ci)

- Trust: OIDC subject `...:pull_request` (PR runs) and `...:ref:refs/heads/main` (the scheduled sweeper).
- May write: `quickread/pr/*` state objects; roles `quickread-pr-*` (create, inline policies and boundary changes only
  with `iam:PermissionsBoundary` = `github-pr-boundary-quickread`; pass only to `bedrock-agentcore` and `lambda`);
  AgentCore runtimes `quickread_pr_*` (create only with tag `Project=quickread-pr`), their endpoints and workload
  identities; guardrails created with and carrying `Project=quickread-pr`; DynamoDB `table/quickread-pr-*`; S3 Vectors
  `bucket/quickread-pr-*`; S3 `quickread-pr-*`; Lambda `function:quickread-pr-*`; log groups
  `/aws/lambda/quickread-pr-*` and `/aws/bedrock-agentcore/runtimes/quickread_pr_*`; ledger
  `suite=golden_pr` and `suite=redteam`.
- May call: Bedrock models (Nova, Titan embeddings, inference profiles); `InvokeAgentRuntime` on `quickread_pr_*`;
  `ApplyGuardrail` on tagged guardrails; `tag:GetResources`; read-only list calls the provider needs.
- Must not: touch `quickread/terraform.tfstate*`, `quickread/ci.tfstate`, `quickread-qa/*`, the `quickread` table,
  `quickread-memory`, `quickread/*` secrets, production roles, runtime, guardrail or Lambdas, or the boundary policy.

## Boundary `github-pr-boundary-quickread`

Ceiling for every role in a PR stack: CloudWatch Logs on PR log groups, X-Ray writes, `cloudwatch:PutMetricData` in
namespace `bedrock-agentcore`, AgentCore workload tokens for `quickread_pr_*`, Bedrock model invocation,
`ApplyGuardrail` on tagged guardrails and the EU guardrail profile, DynamoDB on `table/quickread-pr-*`, S3 Vectors
query/get on `bucket/quickread-pr-*`, `s3:GetObject*` on `quickread-pr-*/*`. Nothing else.
