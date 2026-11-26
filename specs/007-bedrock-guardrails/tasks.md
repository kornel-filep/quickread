# Tasks: Bedrock Guardrails for the agents

**Input**: [spec.md](spec.md), [plan.md](plan.md), [research.md](research.md), [data-model.md](data-model.md),
[contracts/guardrail.md](contracts/guardrail.md), [quickstart.md](quickstart.md)

Tests are required by constitution V for every new branch, so each story has test tasks.

## Phase 1: Setup

- [X] T001 Guardrail resource (PROMPT_ATTACK input HIGH / output NONE, STANDARD tier, `eu.guardrail.v1:0` cross-region profile, GROUNDING 0.7, in `var.bedrock_region`) in infra/main.tf (research R2-R4, R7)
- [X] T002 Runtime env `GUARDRAIL_ID`/`GUARDRAIL_VERSION` and `bedrock:ApplyGuardrail` on the guardrail + the profile in each EU destination region in infra/main.tf; output `guardrail_id` in infra/outputs.tf
- [X] T003 [P] Deploy role: `bedrock:CreateGuardrail/UpdateGuardrail/DeleteGuardrail/GetGuardrail/ListGuardrails` + tagging on `guardrail/*` and the source-region profile in infra/ci/main.tf

## Phase 2: Foundational

- [X] T004 `enabled()`, `flagged(llm, text)`, `grounding(llm, source, summary)` per contracts/guardrail.md in quickread/guard.py
- [X] T005 [P] Unit tests for guard (off = no call; intervened/none; grounding score parsing and FULL scope; exceptions propagate) in tests/test_guard.py

## Phase 3: User Story 1 - Injected instructions never reach the model (P1)

**Independent test**: fake guardrail flags one candidate → model input lacks it, answer `blocked` lists it.

- [X] T006 [US1] Screen candidates before the brief and screen `read_article` text; return `blocked` (data-model.md Digest agent answer.blocked) in quickread/agents.py
- [X] T007 [US1] Intro note when `blocked` is non-empty in quickread/daily.py
- [X] T008 [P] [US1] Tests: candidate dropped, read withheld, all blocked → error, off = unchanged in tests/test_agents.py; intro note in tests/test_daily.py

## Phase 4: User Story 2 - Ungrounded summaries are sent back (P1)

**Independent test**: fake guardrail rejects item 1 → error with score; last submit drops it.

- [X] T009 [US2] Grounding check in `submit_digest` (source = title + excerpt + read text), retry error, drop on last submit, `ungrounded` count (data-model.md Digest agent answer.ungrounded) in quickread/agents.py
- [X] T010 [P] [US2] Tests: retry message, drop on last attempt, all ungrounded → error, read text in source in tests/test_agents.py

## Phase 5: User Story 3 - Read-only chat turn when flagged (P2)

- [X] T011 [US3] Flagged message → change tools refuse, note appended to the user turn, in quickread/agents.py
- [X] T012 [P] [US3] Tests: flagged turn cannot add, list works, next turn can change in tests/test_agents.py

## Phase 6: User Story 4 - Before/after on the golden set (P1)

- [X] T013 [P] [US4] 4 new injection cases sum-031..034, `unfaithful` on ≥ 8 cases (data-model.md summaries.unfaithful) in evals/golden/summaries.jsonl; `injection` on chat-008/chat-019 (data-model.md topic_chats.injection) in evals/golden/topic_chats.jsonl
- [X] T014 [US4] Integrity for `unfaithful` (differs from reference) and chat `injection` (in a message) in evals/golden.py
- [X] T015 [US4] Guardrail section (4 rows), blocked-case scoring in summaries, `guardrail` in the report (data-model.md Eval report.guardrail) in evals/live.py
- [X] T016 [P] [US4] Tests for integrity of the new fields and for the guardrail rows / blocked scoring with a fake client in tests/test_evals.py

## Phase 7: User Story 5 - Visible in operations (P3)

- [X] T017 [US5] `GuardrailBlocked`, `GuardrailUngrounded` in the daily EMF line (data-model.md Run metrics) in quickread/daily.py
- [X] T018 [US5] Guardrail widget on the dashboard in infra/observability.tf
- [X] T019 [P] [US5] EMF test in tests/test_daily.py; plan assertions (prompt-attack filter, STANDARD tier, grounding filter, runtime env) in infra/tests/plan.tftest.hcl

## Phase 8: Polish

- [X] T020 Update specs/006-observability-evals/contracts/telemetry.md, contracts/evals.md and data-model.md with the new metrics, rows and fields; infra/README.md deploy note
- [X] T021 `make check` passes; `/ponytail-review` on the diff

## Dependencies

T001-T003 → T004 → (US1, US2, US3 in any order; all touch agents.py so run sequentially) → US4 (needs guard) → US5 → Polish.
Parallel: T003 with T001-T002; T005, T013 alongside agent work.

## Implementation strategy

MVP = US1 (screening) + infra. US2 and US4 complete the meetup demo; US3 and US5 are small add-ons.

## Phase 9: Convergence

- [X] T022 Assert in infra/tests/plan.tftest.hcl that the dashboard body charts `GuardrailBlocked` and `GuardrailUngrounded` per US5 (partial)
