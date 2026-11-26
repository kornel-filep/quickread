# Implementation Plan: Deploy QuickRead on every merge to main

**Branch**: `claude/project-thread-ita8ly` | **Date**: 2026-11-26 | **Spec**: [spec.md](spec.md)

## Summary

A `deploy` job in the existing `check` workflow runs after `check` passes on a push to `main` (or a manual
run on `main`). It assumes an IAM role through GitHub OIDC, runs `make build`, writes `backend.hcl` (bucket
from the account ID) and `terraform.tfvars` (from the `TFVARS` secret), then `tofu init` and
`tofu apply -auto-approve`. The OIDC provider and role live in a new small root module `infra/ci/` with its
own state key, applied once from Kornel's machine; the main stack never manages them.

## Technical Context

**Language/Version**: GitHub Actions YAML, OpenTofu 1.12 (same as `check`), AWS provider ~> 6.74
**Primary Dependencies**: `aws-actions/configure-aws-credentials@v4` (new), existing setup-uv/node/opentofu actions
**Storage**: existing S3 state bucket `quickread-tofu-state-<account>`; new key `quickread/ci.tfstate`
**Testing**: `tofu test` with a mocked provider in `infra/ci/tests/` (trust scope, self-protection), run by `make check`
**Target Platform**: GitHub-hosted `ubuntu-latest`, AWS eu-central-1
**Project Type**: CI/CD + infrastructure
**Constraints**: no AWS credentials in the cloud session that writes this, so the bootstrap apply runs on Kornel's Mac

## Constitution Check

- I Spec-driven: this spec. Pass.
- II Smallest change: one job added to the existing workflow; one small root module; no new scripts. The
  separate module is justified below. Pass.
- III Serverless: GitHub-hosted runners, nothing idle in AWS. Pass.
- IV IaC: the role and OIDC provider are OpenTofu; the only hand step is the documented one-time
  bootstrap apply of `infra/ci`. Real tfvars stay out of git (GitHub secret). Pass.
- V Safety: no stored keys; trust pinned to `repo:kornel-filep/quickread:ref:refs/heads/main`; permissions
  scoped to QuickRead resource names; the role cannot edit itself (name outside `quickread-*`, IAM actions
  limited to `role/quickread-*`, no `AttachRolePolicy`); trust and self-protection have a test. Pass.

Re-check after design: unchanged, pass.

## Project Structure

```text
.github/workflows/check.yml        # + deploy job, workflow_dispatch
infra/ci/versions.tf               # provider, partial S3 backend
infra/ci/main.tf                   # OIDC provider, deploy role, inline policy
infra/ci/outputs.tf                # role_arn
infra/ci/tests/ci.tftest.hcl       # trust + self-protection asserts
scripts/check.sh                   # validate + test infra/ci too
infra/README.md                    # bootstrap + GitHub settings + how deploys run
```

## Complexity Tracking

| Addition | Why needed | Simpler alternative rejected because |
|---|---|---|
| Separate root module `infra/ci` | The deploy role must not be applied by the runs it authorizes | Putting it in `infra/` lets any merged change widen the deploy role's own permissions, and the main stack's first CI apply would need the role it is creating |
| `aws-actions/configure-aws-credentials` | The standard OIDC-to-STS exchange | A hand-written `aws sts assume-role-with-web-identity` step is more code to get the token and export three variables |

See [research.md](research.md) for the decisions and [quickstart.md](quickstart.md) for the bootstrap and validation.
