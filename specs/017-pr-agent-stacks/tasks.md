---
description: "Tasks: deployed agent stacks for pull-request evals"
---

# Tasks: Deployed agent stacks for pull-request evals

**Input**: `specs/017-pr-agent-stacks/` (spec, plan, research, data-model, contracts/pr-stack.md, quickstart)

**Tests**: constitution V requires tests for new logic; included per story.

**Sequencing**: write on top of `main` after PRs #29, #31 and #32 are merged and deployed. `infra/ci` is applied by hand
from Kornel's Mac (git worktree) after his typed approval; nothing is applied before that.

## Phase 1: Setup

- [ ] T001 Rebase the branch on `main` with #29, #31, #32 merged; confirm `make check` passes before changes

## Phase 2: Foundational (blocks every story)

- [ ] T002 Move the runtime, agent role + policy and guardrail from `infra/main.tf` into `infra/modules/agents/` (`main.tf`, `variables.tf`, `outputs.tf`, `versions.tf`); inputs per data-model.md "Pull-request stack" (names, table, memory index, code object, optional Anthropic secret, model, region, workload identity prefix); production keeps today's names
- [ ] T003 Call the module from `infra/main.tf` with `moved` blocks for `aws_iam_role.agent`, `aws_iam_role_policy.agent`, `aws_bedrockagentcore_agent_runtime.agents`, `aws_bedrock_guardrail.agents`; switch references in `infra/main.tf`, `infra/outputs.tf` and `infra/tests/plan.tftest.hcl` to module outputs/addresses
- [ ] T004 [P] Move the metering proxy from `evals/live.py` to `quickread/metering.py`; `main.py` wraps each request's Bedrock client in it and adds `usage` to every answer (data-model.md "Agent answer"); tests in `tests/test_metering.py` and the runtime handler test
- [ ] T005 [P] Podcast answer gains `blocked` and `read` in `quickread/agents.py` (data-model.md "Agent answer"); test in `tests/test_agents.py`; contract note in `specs/001-mvp-daily-digest/contracts/agent-runtime.md`

## Phase 3: User Story 1 - evals against a deployed agent (P1) 🎯 MVP

**Goal**: one command deploys a PR stack, the evals call it, the gate decides.
**Independent test**: quickstart "One stack by hand" with N=0 on Kornel's Mac.

- [ ] T006 [P] [US1] Article server handler `evals/articles.py` (golden texts by URL path as HTML, 404 otherwise) + `tests/test_articles.py`
- [ ] T007 [US1] Root module `infra/pr/` (`versions.tf`, `main.tf`, `outputs.tf`): table, vector bucket + index, code bucket + `agent.zip`, module `agents`, article server Lambda + role + log group (1 day) + function URL; names and tags per data-model.md "Pull-request stack"; `var.pr` validated as a non-negative integer; outputs per data-model.md "Stack outputs"
- [ ] T008 [US1] `infra/pr/tests/plan.tftest.hcl`: names carry the prefix, tags present, runtime env points at the PR table/memory/guardrail, no production names; add `infra/pr` to `scripts/check.sh`
- [ ] T009 [US1] `scripts/pr_stack.sh up|down` per contracts/pr-stack.md (backend key, lock timeout, outputs to `build/pr-stack.json`, runtime log group cleanup, state delete)
- [ ] T010 [US1] `evals/live.py --stack FILE`: agent calls via `InvokeAgentRuntime` (standard retries), URL prefix swap both ways, real table reset/seed per chat case, real vector index reset/seed per recall question and memory attack, new session per case, podcast/digest red-team signals from answers, chat-attack screening by the runner, `target`/`runtime`/`usage` in the report (data-model.md "Eval report")
- [ ] T011 [US1] Tests for stack mode in `tests/test_evals.py` (fake runtime client: payload shapes, URL swap, session per case, usage summing, reset between cases)
- [ ] T012 [US1] Workflow `.github/workflows/pr-agent.yml` job `eval-gate` per contracts/pr-stack.md; remove the `eval-gate` job from `.github/workflows/check.yml`

## Phase 4: User Story 2 - nothing outlives its check (P1)

**Independent test**: cancel a run mid-deploy, close a PR, leave a stack and run the sweeper; nothing tagged remains.

- [ ] T013 [US2] `destroy` job (PR closed) and `sweep` job (hourly + manual) in `.github/workflows/pr-agent.yml`
- [ ] T014 [US2] `scripts/pr_stack.sh sweep`: stale locks, old states, orphaned runtime log groups, tagged leftovers fail the run

## Phase 5: User Story 3 - a PR cannot touch production (P1)

**Independent test**: `tofu test` in `infra/ci`; live denial checks in quickstart step 7.

- [ ] T015 [US3] `infra/ci/main.tf`: boundary policy `github-pr-boundary-quickread`; PR role trust adds main's subject; grants per contracts/pr-stack.md; drop `ListGuardrails` and untagged `ApplyGuardrail`
- [ ] T016 [US3] `infra/ci/tests/ci.tftest.hcl`: every PR-role write is prefix/tag/state-key scoped, role creation requires the boundary, no grant on production table/memory/secrets/state/boundary, no IAM wildcard
- [ ] T017 [US3] Module role gets an optional `permissions_boundary` (set by `infra/pr`, null in production); test in `infra/pr/tests/plan.tftest.hcl`

## Phase 6: User Story 4 - results and cost visible (P2)

- [ ] T018 [US4] Job summary in `pr-agent.yml`: gate table, cost line from the report's `usage`, stack lifetime; ledger writes and artifact as in specs/014

## Phase 7: Polish

- [ ] T019 [P] Docs: `infra/README.md` (PR stacks, bootstrap, manual run, sweeper), `README.md`, `CLAUDE.md` and `.claude/rules/evals.md`/`infra.md`, `specs/006-observability-evals/contracts/evals.md`
- [ ] T020 `make check` green (ruff, mypy, shellcheck, tflint, checkov skips with reasons, pytest, offline evals, tofu)
- [ ] T021 `tofu plan` of production on Kornel's Mac shows only moves (no create/destroy/update)
- [ ] T022 Apply `infra/ci` from a worktree on Kornel's Mac after his typed approval; run quickstart by hand with N=0
- [ ] T023 Open the PR; the PR's own `eval-gate` run proves deploy, eval, gate, ledger, destroy; record cost and time; refresh the baseline only if the first run shows an explained shift (research R9)
- [ ] T024 `/ponytail-review` on the diff and fix every must-fix finding

## Dependencies

- T002-T003 before T007 (module). T004-T005 before T010. T006 before T007 (zip). T007-T009 before T010's live check.
- US2 and US3 build on US1's script and stack; US4 on US1's report.
- T015-T017 before any CI run (T023).

## Parallel opportunities

- T004, T005, T006 in parallel after T001. T008 and T011 in parallel once their targets exist. T016 alongside T014.

## Implementation strategy

MVP is US1 run by hand from the Mac (T001-T011). Then the CI workflow and cleanup (US2), the identity (US3), the
summary (US4), docs and the live proof.
