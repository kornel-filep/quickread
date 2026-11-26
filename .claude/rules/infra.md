---
paths:
  - "infra/**"
  - ".checkov.yaml"
  - ".github/workflows/**"
---

# Infrastructure checks

- `make lint` runs `tflint` (with the AWS ruleset, `infra/.tflint.hcl`) and `checkov` (`.checkov.yaml`);
  `make check` adds `tofu fmt -check`, `validate` and `tofu test` for `infra/` and `infra/ci/`.
- A checkov rule that does not fit goes into `.checkov.yaml` with its id and the reason; never inline-skip.
- New log groups set `retention_in_days`. New alarms go into `local.alarms` in `infra/observability.tf` so they
  all share the SNS email action; extend the plan test's alarm count.
- New resource types usually need deploy-role permissions in `infra/ci/main.tf`, which Kornel applies by hand
  before the merge (CI cannot change its own role). Say so in the PR.
- Assert new safety-relevant wiring in `infra/tests/plan.tftest.hcl` (mocked providers, no AWS access).
