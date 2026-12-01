# Tasks: AgentCore Optimization with and without QuickRead's checks

**Input**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [data-model.md](data-model.md),
[contracts/](contracts/), [quickstart.md](quickstart.md). Tests are included: constitution V requires a test for new
logic.

## Phase 1: Setup

None: no new project or dependency (botocore already ships `StartRecommendation` and `GetRecommendation`).

## Phase 2: Foundational

- [X] T001 `evals/optimize.py` (new): `SIGNALS` and `AGENT_SECTIONS` (data-model.md Signal.agent, Signal.signal,
  Signal.label, Signal.owner and the sections table), `evaluator(signal)` (data-model.md Signal evaluator ARN; None for
  `quickread` without `AGENTCORE_EVALUATOR_ARN`), `parse(value)` for `<agent>[:<signal>]` (data-model.md
  Recommendation request: default signal is the agent's first; ValueError naming the known pairs otherwise) and
  `sessions(all, agent)` (research R3: sessions with a call by the agent, no call skipped, first 50 in order). Tests in
  `tests/test_optimize.py`: parse defaults and refusals, ARNs, selection and the cap

## Phase 3: User Story 1 - Ask AgentCore for a better prompt from a golden run (P1)

**Independent test**: a summaries run with `--recommend digest` against a stubbed AgentCore reports a `recommendation`
block with the recommended prompt and explanation; the homemade rows and pass or fail equal those of the same run
without it; the QA dashboard starts such a run and shows the recommendation with its difference.

- [X] T002 [US1] `evals/optimize.py`: `start(client, sessions, agent, prompt, signal)` (contracts/recommendation-request.md
  StartRecommendation; data-model.md Recommendation.agent, .signal, .label, .owner, .evaluator, .id, .sessions, .spans,
  .bytes, .status, .prompt, .error: `NOT_STARTED` with the error when the signal is not available or there are no
  sessions, nothing sent), `finish(client, rec, started)` (GetRecommendation every `POLL` seconds; data-model.md
  Recommendation.status, .recommended, .explanation, .seconds, .error and its state transitions, including `DELETING`,
  a `COMPLETED` job without a prompt and the time limit) and `show(rec)` (contracts/report.md Console). Tests with a
  fake client that validates every request and answer against the service model: valid start request, completed after
  polls, failed job, exception on start and on a poll, time limit, unavailable signal, no sessions
- [X] T003 [US1] `evals/live.py`: `--recommend` (docstring; refused with `--stack`, an unknown pair and `--only` without
  a section of the agent, exit 2); the recorder installed and `capture()` on when `--agentcore` or `--recommend`; the job
  started right after the sections with the run's prompt for the agent, finished after AgentCore scoring with the
  20-minute limit from its start (research R5); report `recommendation` (null when off; contracts/report.md). Tests in
  `tests/test_evals.py`: the refusals, `recommendation` null and no AgentCore client call when off, with a stubbed
  AgentCore a summaries run gives the block and the same homemade rows and `passed` as without it (FR-004)
- [X] T004 [P] [US1] `qa/app.py`: `SIGNALS` and `AGENT_SECTIONS` copies (a test asserts they equal `evals/optimize.py`'s),
  config `signals` and `agent_sections` (contracts/qa-api.md), `check_run` validation of `recommend` (data-model.md
  Recommendation request, both 400 messages), `start_run` passes `RECOMMEND` (empty when off), `run_view` returns
  `recommend`. `scripts/qa_run.sh`: `RECOMMEND` non-empty adds `--recommend "$RECOMMEND"`; header comment and log line.
  Tests in `tests/test_qa.py` (config, API refusals and override, run view, run script)
- [X] T005 [P] [US1] `infra/qa/main.tf`: build role `bedrock-agentcore:StartRecommendation` on `*` and
  `bedrock-agentcore:GetRecommendation` on `arn:aws:bedrock-agentcore:<region>:<account>:recommendation/*` (research
  R7); checkov skip reason; `infra/qa/tests/plan.tftest.hcl` (the two statements; no AgentCore action beyond Evaluate,
  StartRecommendation and GetRecommendation)
- [X] T006 [US1] `web/qa/src/types.ts` (`Run.recommend`, `Report.recommendation`, config `signals` and
  `agent_sections`), `web/qa/src/Runs.tsx` ("Recommend a prompt" and "Signal" selects with the hint, sent as
  `recommend`; list line "recommends <agent> prompt"), `web/qa/src/Run.tsx` (setup row; section "AgentCore
  recommendation": signal and whose it is, conversations, seconds, explanation, `lineDiff`/`fold` difference or "no
  change", "No recommendation: <error>", cost note; contracts/qa-api.md UI). Tests in `web/qa/src/App.test.tsx`

## Phase 4: User Story 2 - Verify a recommended prompt with both graders in one click (P1)

**Independent test**: on a run page with a recommendation, the button posts the follow-up request of data-model.md and
opens the new run; the comparison setup shows the recommendation row.

- [X] T007 [US2] `web/qa/src/Run.tsx`: button "Run the evals with this prompt" posting the follow-up run (data-model.md
  Follow-up run: suites, model, judge, guardrail, prompt_cache, agentcore, prompts, recommend, label; the label cut to
  80 characters) and opening it; API errors shown in place. Tests in `web/qa/src/App.test.tsx`: the posted body for a
  source run with an edited prompt of another agent, the label, the navigation, the button absent without a
  recommended prompt
- [X] T008 [P] [US2] `web/qa/src/Compare.tsx`: setup row "Prompt recommendation" (contracts/qa-api.md UI). Test in
  `web/qa/src/App.test.tsx`

## Phase 5: User Story 3 - Compare AgentCore Optimization with and without QuickRead's checks (P2)

**Independent test**: the digest agent offers the QuickRead judge rubric; without `AGENTCORE_EVALUATOR_ARN` its
recommendation is reported not available and nothing is sent; the run page names the rubric as QuickRead's.

- [X] T009 [US3] `specs/023-agentcore-evaluations/tasks.md` T014, `plan.md`, `quickstart.md` and `contracts/qa-api.md`:
  the second PR also passes the evaluator's ARN as `AGENTCORE_EVALUATOR_ARN` (CodeBuild variable next to
  `AGENTCORE_EVALUATOR_ID`; research R4). Tests already in T001 (ARN from the variable), T002 (not available, nothing
  sent) and T006 (whose signal it is on the run page). Shipped with specs/023's second PR (#47)

## Phase 6: Polish

- [X] T010 [P] Pointers: `.claude/rules/evals.md` (one line on `--recommend`), `specs/006-observability-evals/contracts/evals.md`
  and `specs/016-qa-dashboard/contracts/qa-api.md` to this feature's contracts
- [X] T011 `UV_PYTHON=3.13 make check` passes; `/ponytail-review` on the diff, fix every must-fix

## Dependencies

T001 before T002, T003 and T004 (the table). T002 before T003. T003 before T006 (the block the page reads). T006
before T007 (the section the button sits in). T004 and T005 next to T002 and T003. US1 and US2 ship together (the
verification is the slide); US3's code is in US1's tasks, and its evaluator arrives with specs/023's second PR.

## Parallel examples

- T004 and T005 next to T002 and T003 (different files); T008 next to T007; T010 any time.

## Implementation strategy

One PR, after specs/023's first PR merges and independent of its second (the QuickRead signal reports "not available"
until that one deploys). MVP order if cut: US1 (recommendation in the report and on the run page), US2 (one-click
verification and the comparison row), US3 (the QuickRead signal, live once the evaluator is deployed). The PR states
that the recommendation is unverified live until the first QA run with one, that the eval gate does not run it
(`--stack`), and what a recommendation and its follow-up run cost.

## Phase 7: Convergence

- [X] T012 Show the full recommended prompt on the run page (a collapsible "Recommended prompt" block next to the difference) in `web/qa/src/Run.tsx`, with its test in `web/qa/src/App.test.tsx`, per FR-007 / US1/AC1 (partial)
- [X] T013 Parse each GetRecommendation answer inside `finish`'s exception guard in `evals/optimize.py`, so a malformed answer becomes the block's error instead of ending the run, with a test in `tests/test_optimize.py`, per FR-005 (partial)

## Phase 8: Live findings (spike of 2026-11-30, research R11)

- [X] T014 Leave out the golden cases with a planted injection (summaries and topic chats with an `injection`, podcasts on such a summary) from the sessions `start` sends, and record their number as `left_out` (data-model.md Recommendation.left_out, Recommendation.error) in `evals/optimize.py`, with tests in `tests/test_optimize.py`, per FR-002 and the edge case on planted injections
- [X] T015 Print the left-out count on the console line (contracts/report.md Console) in `evals/optimize.py`, with its test in `tests/test_optimize.py`
