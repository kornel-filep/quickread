# Tasks: Deploy QuickRead on every merge to main

**Input**: [spec.md](spec.md), [plan.md](plan.md), [research.md](research.md), [quickstart.md](quickstart.md)
**Tests**: one `tofu test` file for the deploy role's trust and self-protection (constitution V: security).

## Phase 1: Setup

- [X] T001 Provider and partial S3 backend for the new root module in `infra/ci/versions.tf` (same provider constraint and `default_tags` as `infra/versions.tf`)

## Phase 2: User Story 2 - Credentials cannot leak or be borrowed (P1)

Goal: an OIDC-only deploy role, pinned to `main`, scoped to QuickRead, unable to edit itself (FR-002..005, research R2-R4).
Independent test: `tofu -chdir=infra/ci test` passes.

- [X] T002 [US2] GitHub OIDC provider, role `github-deploy-quickread` with the `main`-only trust, and the inline policy from research R4 in `infra/ci/main.tf`; `role_arn` output in `infra/ci/outputs.tf`
- [X] T003 [US2] Mock-provider plan test asserting the trust `sub`/`aud`, that the role name is outside `quickread-*`, that IAM write actions are limited to `role/quickread-*` and that no statement allows `iam:AttachRolePolicy` or the `ci.tfstate` object, in `infra/ci/tests/ci.tftest.hcl`

## Phase 3: User Story 1 - A merge deploys itself (P1)

Goal: push to `main` → check → build → apply, never overlapping, never on PRs (FR-001, FR-006..008, research R1, R5, R6).
Independent test: quickstart "Ongoing".

- [X] T004 [US1] `deploy` job (`needs: check`, `if` main push or manual run and `vars.AWS_ROLE_ARN` set, `id-token: write`, `concurrency: deploy`) plus `workflow_dispatch` in `.github/workflows/check.yml`; job writes `infra/backend.hcl` from the example and `infra/terraform.tfvars` from `secrets.TFVARS` (fail clearly if empty), runs `make build`, `tofu init`, `tofu apply -auto-approve -input=false`

## Phase 4: Polish

- [X] T005 [P] Validate and test `infra/ci` in `scripts/check.sh`
- [X] T006 [P] "Deploy from GitHub" section in `infra/README.md`: bootstrap of `infra/ci`, the `AWS_ROLE_ARN` variable and `TFVARS` secret, how deploys run, and that role changes are applied by hand (FR-009)
- [X] T007 Run `make check` (or the tofu parts where the sandbox allows) and a review of the workflow YAML

## Dependencies

T001 → T002 → T003. T004 is independent of T002/T003 in files but needs the role to run. T005/T006 after T002. T007 last.

## Strategy

All stories ship together in one PR; the deploy job stays skipped until the bootstrap sets `AWS_ROLE_ARN`.

## Convergence (2026-11-26)

Converged against FR-001..009 and SC-003: `make check` passes (main stack 2/2, `infra/ci` 1/1 tofu tests);
the `infra/ci` test fails as expected when the trust is widened, the role is renamed into `quickread-*` or
`iam:AttachRolePolicy` is added. Not verifiable offline: the first real apply of `infra/ci` and the first
deploy run (SC-001), which need AWS credentials; a missing read permission would show there as an
`AccessDenied` naming the action.
