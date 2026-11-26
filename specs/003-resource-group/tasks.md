# Tasks: One place to see every QuickRead resource

- [x] T001 `aws_resourcegroups_group.quickread` with the tag query in `infra/main.tf`; console link output in `infra/outputs.tf` (FR-001)
- [x] T003 Bootstrap tag for the state bucket and a "Find every resource" section in `infra/README.md` (FR-002, FR-003)
- [x] T004 `make check`, `tofu apply`, list the group's resources (SC-001)

## Convergence (2026-11-26)

Converged against FR-001..003. Applied; the group lists 10 resources (both Lambdas, both log groups, table,
code and state buckets, secret, SES identity, the group). Not listed: IAM roles, budget, AgentCore runtime,
schedule (documented in `infra/README.md`). The group's description only accepts letters, digits, spaces,
`_ . -`, which the first apply hit.
