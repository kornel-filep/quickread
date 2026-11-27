# Implementation Plan: Deployed agent stacks for pull-request evals

**Branch**: `claude/project-thread-4b1h5u` | **Date**: 2026-11-27 | **Spec**: [spec.md](spec.md)

## Summary

The agent runtime, its role and the guardrail move into a shared OpenTofu module (`infra/modules/agents`) that
production keeps using through `moved` blocks. A new root module `infra/pr` deploys that module per pull request with
`quickread-pr-<N>` / `quickread_pr_<N>` names, its own state key `quickread/pr/<N>.tfstate`, a throwaway table, story
index, code bucket and a tiny article server (Lambda function URL) that serves the golden texts over HTTPS.
`scripts/pr_stack.sh up|down|sweep` wraps init, apply, destroy and orphan sweeping. A new workflow
`.github/workflows/pr-agent.yml` runs `eval-gate` (build, deploy, evals against the deployed runtime, gate, ledger,
destroy in an `always()` step), `destroy` on PR close, and an hourly `sweep`. `evals/live.py --stack` calls the
deployed runtime for every agent run and seeds the stack's own stores; the runtime reports its token and guardrail
usage so the run's cost is known. The PR OIDC role from specs/014 gains prefix-scoped deploy rights and a fixed
permissions boundary for every role it creates. Details: [research.md](research.md).

## Technical Context

- **Python 3.14** (evals, agents), OpenTofu 1.12, AWS provider ~> 6.74, GitHub Actions. No new dependency or provider.
- **AWS**: AgentCore Runtime, Bedrock (Nova 2 Lite, Nova Pro judge, Titan embeddings, Guardrails), DynamoDB, S3,
  S3 Vectors, Lambda function URL, IAM, CloudWatch Logs, Resource Groups Tagging API. eu-central-1.
- **Testing**: pytest (eval runner in stack mode with stubbed AWS calls, article server, metering, `main.py` usage),
  `tofu test` with mocked providers for `infra/`, `infra/pr` and `infra/ci` (names, tags, isolation, boundary), the
  existing `make check`. The end-to-end proof is a real pull-request run (quickstart).
- **Scale/cost**: one stack per open, ready, AI-relevant pull request; it lives one run (target under 40 minutes,
  under USD 1, SC-003/SC-004). Same golden set and red team as specs/014 (~150 agent runs + judge).
- **Constraints**: the PR identity is the security boundary (a PR edits its own workflow); `infra/ci` is applied by
  hand from Kornel's Mac after his typed approval; nothing is applied before #32 is merged and deployed.

## Constitution Check

- **I. Spec-driven**: spec, plan, research, data model, contracts, quickstart and tasks in the PR. Pass.
- **II. Smallest complete change**: one module extracted (needed for FR-002), one root module, one script, one
  workflow, one handler file; the eval runner gains a mode, not a second runner. The module is the one new
  abstraction, justified below. Pass with the table entry.
- **III. Serverless-first**: AgentCore, Lambda, DynamoDB on demand, S3 Vectors; nothing idles (stacks live under an
  hour). Pass.
- **IV. OpenTofu**: every resource, including the boundary and role, is OpenTofu; per-PR state in the existing state
  bucket; no hand-made resources. Pass.
- **V. Safety and tests**: least privilege with a permissions boundary; no PR access to production data, secrets or
  state; the article server serves only synthetic golden text; new logic (stack-mode runner, URL swapping, usage
  aggregation, article server, sweep selection) gets tests; `tofu test` asserts the IAM limits. Pass.
- **VI. Observable and evaluated**: the PR stack's runtime keeps ADOT tracing (same module); every new log group has a
  retention, and the runtime's self-created log groups are deleted with the stack; eval bars and the baseline are
  unchanged unless the first run shows an explained shift (R9). Pass.

**Post-design re-check**: passes.

## Project Structure

### Documentation (this feature)

```text
specs/017-pr-agent-stacks/
├── spec.md, plan.md, research.md, data-model.md, quickstart.md, tasks.md
├── contracts/pr-stack.md
└── checklists/requirements.md
```

### Source Code

```text
infra/modules/agents/        # new: runtime, agent role + policy, guardrail (moved from infra/main.tf)
infra/main.tf                # calls the module; moved blocks; references switch to module outputs
infra/outputs.tf, infra/tests/plan.tftest.hcl
infra/pr/                    # new root: versions.tf, main.tf, outputs.tf, tests/plan.tftest.hcl
infra/ci/main.tf, outputs.tf, tests/ci.tftest.hcl   # PR role grants, boundary policy, main subject for the sweeper
main.py                      # usage in every answer
quickread/metering.py        # new: the metering proxy (moved from evals/live.py)
quickread/agents.py          # podcast answer gains blocked and read
evals/live.py                # --stack mode
evals/articles.py            # new: the article server's Lambda handler
scripts/pr_stack.sh          # new: up | down | sweep
scripts/check.sh             # validate + test infra/pr
.github/workflows/pr-agent.yml   # new: eval-gate, destroy, sweep
.github/workflows/check.yml      # eval-gate job removed
tests/test_evals.py, tests/test_metering.py, tests/test_main.py (or existing runtime tests), tests/test_articles.py
infra/README.md, README.md, CLAUDE.md, .claude/rules/evals.md, .claude/rules/infra.md
specs/006-observability-evals/contracts/evals.md, specs/001-mvp-daily-digest/contracts/agent-runtime.md
```

**Structure Decision**: infrastructure stays in `infra/` (root modules `infra`, `infra/ci`, `infra/qa`, and now
`infra/pr`, plus the first shared module under `infra/modules/`); Python stays in `quickread/` and `evals/`.

## Complexity Tracking

| Addition | Why | Simpler option rejected |
|---|---|---|
| Shared module `infra/modules/agents` + `moved` blocks | FR-002: PR stacks must deploy the same runtime/role/guardrail definition as production, including PR changes to it | copying the resources into `infra/pr` (drifts; infra changes untested) |
| Article server Lambda in the PR stack | the deployed agent must fetch articles over HTTPS like production, with no test hook in agent code | presigned URLs (too long for the model to copy); public S3 (blocked, unsafe); agent-side fixture flag (the agent would know it is tested) |
| Permissions boundary policy | a PR controls its tofu code and workflow; without it, role creation is a privilege escalation | no boundary (unsafe); separate AWS account (upgrade path, needs an organisation and cross-account ledger) |
| Hourly sweeper workflow | spec FR-007: killed runs and crashes must not leave stacks | relying on `always()` alone (a killed runner or hard crash skips it) |
| `usage` in runtime answers | FR-010: the agent's tokens are spent inside AWS, out of the runner's sight | CloudWatch Bedrock metrics (account-wide), Cost Explorer (a day late) |
