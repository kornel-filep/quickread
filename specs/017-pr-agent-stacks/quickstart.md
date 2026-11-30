# Quickstart: deployed agent stacks for pull-request evals

## Offline (any machine)

```sh
make check   # unit tests (stack-mode runner, article server, metering), tofu validate/test for infra, infra/pr, infra/ci
```

## One stack by hand (Kornel's Mac, AWS credentials)

```sh
make build
scripts/pr_stack.sh up 0                     # stack quickread_pr_0_agents, state quickread/pr/0.tfstate
uv run python evals/live.py --stack build/pr-stack.json --report build/eval-report.json
uv run python evals/gate.py build/eval-report.json
scripts/pr_stack.sh down 0
aws resourcegroupstaggingapi get-resources --tag-filters Key=PullRequest,Values=0   # expect []
```

Expected: every agent line in the eval output comes from the stack; the report has `"target": "stack"` and a
`usage` with agent and runner parts; the gate prints its table; nothing tagged `PullRequest=0` is left.

## In CI (after infra/ci is applied)

1. Open a ready pull request that touches `quickread/` or `evals/`.
2. `pr-agent / eval-gate` deploys `quickread_pr_<N>_agents`, runs the evals, gates, writes the ledger and destroys.
3. Job summary: gate table, `Cost: ~$x.xx (agent $a, judge and guardrail scores $b)`, `Stack lifetime: m min`.
4. Cancel a run during deploy: its last step destroys what was created.
5. Close the pull request: `pr-agent / destroy` runs and finds nothing left.
6. `pr-agent / sweep` (manual run) reports no leftovers.
7. Isolation check, once, with the PR role: `aws dynamodb get-item --table-name quickread ...` and
   `aws s3 cp s3://quickread-tofu-state-<account>/quickread/terraform.tfstate -` are denied.
