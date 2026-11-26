# Tasks: Observability and AI quality strategy

**Input**: [spec.md](spec.md), [plan.md](plan.md), [research.md](research.md), [data-model.md](data-model.md),
[contracts/](contracts/), [quickstart.md](quickstart.md)

**Tests**: required by constitution V for new logic (spans, EMF, eval scorers, infra wiring).

## Phase 1: Setup

- [X] T001 Add ruff and mypy config, dev deps (`ruff`, `mypy`) and dependency group `agent` (`aws-opentelemetry-distro`, included in `dev`) in pyproject.toml; refresh uv.lock
- [X] T002 Apply `ruff format` and the safe `ruff check --fix` fixes to existing Python as a separate no-behaviour commit (quickread/, tests/, evals/, main.py)

## Phase 2: Foundational

- [X] T003 Fix the remaining ruff and mypy findings (S310 noqa with reason in quickread/collect.py, type hints for SESSIONS/ASKED_REMOVAL in quickread/agents.py, unused import in tests/conftest.py)

## Phase 3: User Story 4 - Every change is checked the same way (P1)

**Goal**: one command runs every linter, the tests and the offline evals, locally and in CI.
**Independent test**: break a lint rule in a branch → `make check` and CI fail; fix → pass.

- [X] T004 [P] [US4] Add oxlint (dev dep, `lint` script, `.oxlintrc.json` with react/typescript/import plugins) in web/package.json and web/.oxlintrc.json; inline-disable the deliberate `set-state-in-effect` in web/src/api.ts with the reason
- [X] T005 [P] [US4] Add infra/.tflint.hcl (terraform recommended preset + aws ruleset 0.47.0) and .checkov.yaml (one skip per rule with reason, research R8)
- [X] T006 [US4] Add the lint section (ruff check, ruff format --check, mypy, shellcheck, oxlint, tflint, checkov; SKIPPED when a tool is missing locally) to scripts/check.sh and a `lint` target to Makefile
- [X] T007 [US4] Install tflint (setup-tflint) in the `check` job of .github/workflows/check.yml

## Phase 4: User Story 1 - The golden dataset (P1)

**Goal**: ~100 labelled cases, scored offline on every PR and live against Bedrock with CloudWatch publishing.
**Independent test**: `uv run python evals/offline.py` passes without credentials; `make eval-live` scores every case.

- [X] T008 [US1] Move evals/data/topics.json → evals/golden/catalogue.json and evals/data/articles.jsonl → evals/golden/ranking.jsonl with `id` fields; add 4 new ranking cases (data-model.md `ranking.jsonl`: id, url, title, source, published, excerpt, lang, label)
- [X] T009 [US1] Move evals/data/live_topic_chats.json → evals/golden/topic_chats.jsonl with `id`; add 15 new cases (data-model.md `topic_chats.jsonl`: id, name, initial, messages, checks keys)
- [X] T010 [P] [US1] Write evals/golden/summaries.jsonl with 30 cases (data-model.md `summaries.jsonl`: id, url, title, source, published, excerpt ≤ 1000 chars, key_facts 2-4, reference, optional injection)
- [X] T011 [US1] Point evals/offline.py at the golden files; add `reference summaries pass` (validate + numbers check) and `golden integrity` (unique ids, ≥ 20 per area, topics accepted by the store, fields per data-model.md) per contracts/evals.md
- [X] T012 [US1] Rework evals/live.py on the golden files: topic chats, one ranking run (precision, must-include recall, leaks), summary cases in parallel with judge faithfulness + key-fact coverage + numbers check + injection check; `--publish` (PutMetricData `QuickRead/Evals`, `Suite=golden`) and `--report FILE` (data-model.md Eval report); bars per contracts/evals.md
- [X] T013 [P] [US1] Unit-test the numbers check and the report/publish shaping in tests/test_evals.py
- [X] T014 [US1] `make eval-live` passes ARGS through (Makefile); add the opt-in `eval-live` job after `deploy` in .github/workflows/check.yml (repo variable `LIVE_EVALS`, OIDC role, uploads the report)
- [X] T015 [US1] Grant the deploy role `bedrock:InvokeModel` (Nova models/profiles) and `cloudwatch:PutMetricData` (namespace `QuickRead/Evals`) in infra/ci/main.tf

## Phase 5: User Story 2 - Follow one request end to end (P1)

**Goal**: one trace from the Lambda through the runtime to each model and tool call.
**Independent test**: in-memory exporter test of the agent/tool spans; live trace after deploy.

- [X] T016 [US2] Add `invoke_agent`/`execute_tool` spans with GenAI attributes (contracts/telemetry.md) to `run()` and pass `session_id` through `run_digest_agent`/`run_topics_agent` in quickread/agents.py and main.py
- [X] T017 [P] [US2] Test span names, attributes, token sums, error status on a failing tool and on AgentError in tests/test_obs.py
- [X] T018 [US2] Build quickread.zip (Lambdas, no OpenTelemetry) and agent.zip (+ `agent` group) in scripts/build.sh
- [X] T019 [US2] Lambdas: ADOT layer (`adot_layer_arn` variable), `AWS_LAMBDA_EXEC_WRAPPER`, X-Ray active tracing, Application Signals managed policy + X-Ray write; runtime: agent zip object and entry point `opentelemetry-instrument main.py` in infra/main.tf and infra/variables.tf
- [X] T020 [US2] Transaction Search (log resource policy + trace segment destination) in infra/observability.tf
- [X] T021 [US2] Assert layer, tracing mode, wrapper env and runtime entry point in infra/tests/plan.tftest.hcl

## Phase 6: User Story 3 - Alerts and dashboard (P2)

**Goal**: email on failure, one dashboard.
**Independent test**: plan test sees every alarm with the SNS action; EMF unit tests; live forced failure.

- [X] T022 [US3] Add `emf()` in quickread/obs.py; emit the run metrics (data-model.md Run metrics) in quickread/daily.py and `ChatFailed` in quickread/web.py
- [X] T023 [P] [US3] Test the EMF line shape and that the daily run and a failed chat emit it (no secrets in the chat-failure line) in tests/test_daily.py and tests/test_web.py
- [X] T024 [US3] Lambda native JSON logging in infra/main.tf
- [X] T025 [US3] Model invocation logging (log group 30 d, role, configuration), SNS topic + email subscription, the five alarms, and the `quickread` dashboard in infra/observability.tf
- [X] T026 [US3] Assert alarms → SNS, invocation logging text-only, log retention in infra/tests/plan.tftest.hcl
- [X] T027 [US3] Grant the deploy role the new resource permissions (SNS, CloudWatch alarms/dashboards, X-Ray and Bedrock logging settings, log resource policy, the invocation log group, PassRole to bedrock, attach the managed policy, read the ADOT layer) in infra/ci/main.tf

## Phase 7: Polish & rules

- [X] T028 Amend the constitution with principle VI "Observable and evaluated" (v1.1.0) via /speckit-constitution in .specify/memory/constitution.md
- [X] T029 [P] Add the observability/testing section to CLAUDE.md and path-scoped rules in .claude/rules/observability.md, .claude/rules/evals.md, .claude/rules/infra.md
- [X] T030 [P] Update README.md (commands, observability) and infra/README.md (pre-merge steps, Application Signals discovery, live evals variable)
- [X] T031 Run `make check`; `/ponytail-review` on the diff and fix every must-fix

## Dependencies

- T001 → T002 → T003 → everything else (formatting first so later diffs stay clean).
- US4 (T004-T007) needs no other story. US1 (T008-T015) and US2 (T016-T021) are independent of each other.
- US3's T024/T025 edit the same files as US2's T019/T020: do US2 first.
- T027 and T015 both edit infra/ci/main.tf: do them together.

## Parallel examples

- US4: T004 (web) and T005 (infra configs) in parallel.
- US1: T010 (summaries data) while T008/T009 move data; T013 with T012.
- US2/US3: tests T017 and T023 in parallel with infra tasks.

## Implementation strategy

All of Stories 1-4 ship in this PR (spec assumption). Story 5 is the next PR after the live checks in
quickstart.md pass.

## Phase 8: Convergence

- [X] T032 Set 30-day retention on the AWS-created log groups (`aws/spans`, `/aws/application-signals/data`, the runtime's `/aws/bedrock-agentcore/runtimes/…`) with a documented one-time CLI step in infra/README.md and a `shortcut:` note in infra/observability.tf, since importing them would conflict with the services that create them per FR-023 (partial)
- [X] T033 Record the monthly cost estimate (custom metrics, alarms, dashboard, spans, invocation logs, live evals) in specs/006-observability-evals/research.md per FR-022 (partial)
