# Tasks: Prompt experiments on the QA dashboard

**Input**: [plan.md](plan.md), [spec.md](spec.md), [data-model.md](data-model.md), [contracts/qa-api.md](contracts/qa-api.md),
[research.md](research.md). Tests are included: constitution V requires a test for new logic.

## Phase 1: Setup

None: no new project, dependency or service.

## Phase 2: Foundational

- [x] T001 Add `PROMPT_AGENTS`, `prompts()` and `use_prompts(overrides)` (unknown agent -> ValueError) to `quickread/agents.py`, with a test in `tests/test_agents.py` that an override changes what `run_digest_agent` sends as system prompt and `prompts()` returns it

## Phase 3: User Story 1 - See the prompts a run used (P1)

**Independent test**: a live run's report and run page list the three prompts, marked production.

- [x] T002 [US1] `evals/live.py`: report gains `prompts` and `edited_prompts` (data-model.md Live report.prompts, Live report.edited_prompts); extend `tests/test_evals.py::test_live_run_scores_reports_and_publishes`
- [x] T003 [P] [US1] `quickread/ledger.py` `from_report`: `prompt_hash` over the report's prompts (data-model.md Ledger record.prompt_hash); test in `tests/test_ledger.py`
- [x] T004 [P] [US1] `web/qa/src/types.ts` + `web/qa/src/Run.tsx`: Prompts card (collapsed details per agent, production / edited badge, "no prompts recorded"); test in `web/qa/src/App.test.tsx`

## Phase 4: User Story 2 - Start a run with edited prompts (P1)

**Independent test**: a run with an edited digest prompt uses it, shows label and "edited: digest"; production untouched.

- [x] T005 [US2] `evals/live.py --prompts FILE` (refused with `--stack`, unknown agent, non-string/blank text) applying `agents.use_prompts`; tests in `tests/test_evals.py`
- [x] T006 [US2] `scripts/qa_run.sh`: `PROMPTS_KEY` -> copy to `build/prompts.json` and pass `--prompts`; tests in `tests/test_qa.py` (run-script stub)
- [x] T007 [US2] `qa/app.py`: `/api/config` prompts; `check_run` validates prompts and label (data-model.md Validation.prompts, Validation.label); `start_run` drops overrides equal to production, writes `prompts/<sha256>.json`, passes `PROMPTS_KEY`/`PROMPT_AGENTS`/`LABEL` (data-model.md Run.label, Run.edited_prompts); `run_view` returns `label`, `edited_prompts`; tests in `tests/test_qa.py`
- [x] T008 [US2] `infra/qa/main.tf`: Lambda `s3:PutObject` on `prompts/*`, build `s3:GetObject` on `prompts/*`; assert in `infra/qa/tests/plan.tftest.hcl`
- [x] T009 [US2] `web/qa/src/Runs.tsx`: label input, per-agent prompt editors pre-filled from config with Reset and edited mark, send only edited prompts; run list shows label and edited agents; test in `web/qa/src/App.test.tsx`

## Phase 5: User Story 3 - See which prompts differ (P1)

**Independent test**: comparing a production run with an edited-digest run marks Prompts as differing and diffs only the digest prompt.

- [x] T010 [US3] `web/qa/src/Compare.tsx`: `lineDiff` (LCS) with context folding, "Label" and "Prompts" set-up rows, "Prompt changes" section per differing agent vs A, unknown-prompts note; tests in `web/qa/src/App.test.tsx`

## Phase 6: User Story 4 - Claude in the cost (P2)

**Independent test**: a Claude call through a metered client is counted and priced.

- [x] T011 [P] [US4] `quickread/agents.py` `converse` adds Claude usage to a `metering.Metered` client; `quickread/metering.py` Claude list prices (research R5); tests in `tests/test_agents.py`, `tests/test_metering.py`

## Phase 7: Polish

- [x] T012 [P] Point `specs/016-qa-dashboard/contracts/qa-api.md` at the delta contract; one line on `--prompts` in `.claude/rules/evals.md` and the `evals/live.py` docstring
- [x] T013 `UV_PYTHON=3.13 make check` passes; `/ponytail-review` on the diff, fix every must-fix

## Dependencies

T001 before T002, T005, T007, T011. T005 before T006. T007 before T009. T002 before T004 and T010 (report shape).
US1-US3 ship together (one PR); US4 is independent.

## Parallel examples

- T003, T004, T008, T011 touch different files and can run alongside the US2 backend tasks.

## Implementation strategy

One PR: the talk needs the three P1 stories together. MVP order if cut: US1 (record), US2 (override), US3 (diff), US4.
