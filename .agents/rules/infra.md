---
paths:
  - "infra/**"
  - ".checkov.yaml"
  - ".github/workflows/**"
---

# Infrastructure checks

- `make lint` runs `tflint` (with the AWS ruleset, `infra/.tflint.hcl`) and `checkov` (`.checkov.yaml`);
  `make check` adds `tofu fmt -check`, `validate` and `tofu test` for `infra/`, `infra/ci/`, `infra/modules/agents/` and `infra/pr/`.
- A checkov rule that does not fit goes into `.checkov.yaml` with its id and the reason; never inline-skip.
- New log groups set `retention_in_days`. New alarms go into `local.alarms` in `infra/observability.tf` so they
  all share the SNS email action; extend the plan test's alarm count.
- New resource types usually need deploy-role permissions in `infra/ci/main.tf`, which Kornel applies by hand
  before the merge (CI cannot change its own role). Say so in the PR.
- Assert new safety-relevant wiring in `infra/tests/plan.tftest.hcl` (mocked providers, no AWS access).
- The agents' runtime, role and guardrail live in `infra/modules/agents`, shared by production (`infra/main.tf`) and the
  pull-request stacks (`infra/pr`, specs/017-pr-agent-stacks). A new AWS resource or call there also needs a grant for the
  PR role and the boundary `github-pr-boundary-quickread` in `infra/ci/main.tf`, scoped to `quickread-pr-*` /
  `quickread_pr_*` or the `Project=quickread-pr` tag, plus an assertion in `infra/ci/tests/ci.tftest.hcl`.
