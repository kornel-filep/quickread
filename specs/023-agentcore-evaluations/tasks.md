# Tasks: AgentCore Evaluations next to the homemade evals

**Input**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [data-model.md](data-model.md),
[contracts/](contracts/), [quickstart.md](quickstart.md). Tests are included: constitution V requires a test for new
logic.

## Phase 1: Setup

None: no new project or dependency (botocore already ships `bedrock-agentcore` `Evaluate`).

## Phase 2: Foundational

- [X] T001 `evals/agentcore.py` (new), capture: `capture()` context manager (thread-local, one per golden case) and `install()` that swaps `agents.run` for a recorder of data-model.md Captured call (`agent`, `model`, `system`, `tools`, `messages`, `first`, `last`, `final`, `error`, `started_ns`, `ended_ns`); calls outside a capture pass straight through and the recorder re-raises what `run` raises. Tests in `tests/test_agentcore.py` with a fake model: two parallel captures stay apart, the digest agent's second "submit now" call is its own call, a topic chat's turns share one conversation with the right `first`/`last`, nothing is recorded outside a capture
- [X] T002 `evals/agentcore.py`, documents: `documents(session)` builds the span documents of contracts/agentcore-input.md (scope, `session.id` and `gen_ai.operation.name` on every span, one trace per call, chat spans per model call with system, input and output message JSON, execute_tool spans with arguments, result and error status, invoke_agent prompt and answer in both attribute pairs; data-model.md Session.answer on the last trace, research R4). Tests: span counts and parents for a run with two tool calls, message JSON for text, tool call and tool response blocks, an error tool result, increasing times, a second trace for a second call

## Phase 3: User Story 1 - Score a golden run with AgentCore's evaluators (P1)

**Independent test**: a summaries run with `--agentcore` against stubbed AgentCore reports one row per evaluator
with a mean score and an `agentcore` block; the homemade rows and pass or fail equal those of the same run without
it.

- [X] T003 [US1] `evals/agentcore.py`, ground truth and plan: the section plan table (data-model.md Section plan, every row: evaluator id, label, level, ground truth, pair) and `references(session, plan_row, trace_ids)` from data-model.md Session.expected and Session.assertions (data-model.md Ground truth for summaries, chats, ranking). Tests: assertions per chat field, the ranking recall count, the reference on the last trace only, no reference input for evaluators that read none
- [X] T004 [US1] `evals/agentcore.py`, evaluation: `score(sessions, client, evaluator_id, deadline)` sends one `Evaluate` per (session, evaluator, ≤10 targets) from a pool of 8 (research R10), skips TOOL_CALL for sessions without tool calls, turns results into data-model.md Result (Result.value as the mean, Result.passed at ≥ 1.0 with tolerance, Result.labels, Result.explanation at most 300 characters, Result.tokens_in, Result.tokens_out, Result.error, Result.ignored); a request exception, an `errorCode`, a missing results list, the session's `reason`, a missing `AGENTCORE_EVALUATOR_ID` and the time limit each become Result.error. Tests with botocore's `Stubber` and `validate_parameters` against the service model: valid requests per level, batching of 11 targets, every error path, the deadline leaves the rest "time limit"
- [X] T005 [US1] `evals/live.py`: `--agentcore` (refused with `--stack`, exit 2; docstring), `agentcore.install()` when on; capture around each case in `_summarize`, `_podcast`, each topic chat and `ranking_run` (no capture when off); each section records its sessions with Session.answer and Session.reason (no answer, held back by the guardrail) and the homemade verdicts per pair (data-model.md Session.homemade); scoring at the end with a 10-minute deadline; report `agentcore` (null when off; contracts/report.md). Tests in `tests/test_evals.py`: refusal, `agentcore` null and no AgentCore client when off, with a stubbed AgentCore the homemade rows and `passed` equal those of the run without it (SC-005, FR-003, FR-011)

## Phase 4: User Story 2 - See where AgentCore and the homemade evals agree, and what each costs (P1)

**Independent test**: the report's pairs give the four counts, agreement and disagreeing cases; rows carry agreement,
tokens, cost and seconds; the QA run page shows them; a non-boolean `agentcore` is refused.

- [X] T006 [US2] `evals/agentcore.py`: `pairs(results, sessions)` (data-model.md Pair: Pair.both_pass, Pair.both_fail, Pair.only_agentcore_fails, Pair.only_quickread_fails, Pair.agreement, Pair.disagreements at most 20), cost per research R9 (built-in list prices; custom evaluations at $1.50 per 1,000 plus judge tokens at `metering`'s price), `rows(...)` and `block(...)` (data-model.md Report additions, contracts/report.md). Tests: counts and agreement on a small table, None agreement without overlap, rows omitted when nothing scored, `agentcore scored (info)`, cost arithmetic
- [X] T007 [US2] `evals/live.py`: time and cost the homemade judge calls in `summary_run` and `podcast_run` and add `judge seconds (info)` and
  `judge cost usd (info)` (SC-004: the two graders' costs side by side); add the AgentCore rows and usage. Tests in `tests/test_evals.py`
- [X] T008 [P] [US2] `qa/app.py`: `check_run` refuses a non-boolean `agentcore` (data-model.md Run setup), `start_run` passes `AGENTCORE=on|off` (default off), `run_view` returns `agentcore` true, false or null. `scripts/qa_run.sh`: `AGENTCORE=on` adds `--agentcore`, header comment and log line. Tests in `tests/test_qa.py` (API and run-script tests)
- [X] T009 [US2] `web/qa/src/types.ts` (`Run.agentcore`, `Report.agentcore`), `web/qa/src/Runs.tsx` ("AgentCore Evaluations" checkbox, unchecked, hint; list line "AgentCore on"), `web/qa/src/Run.tsx` (setup row; section "AgentCore vs QuickRead": pairs table, disagreeing cases, pass rule, usage, not-scored reasons), `web/qa/src/Compare.tsx` (setup row; contracts/qa-api.md UI). Tests in `web/qa/src/App.test.tsx`

## Phase 5: User Story 3 - Run QuickRead's own judge rubric inside AgentCore (P2)

**Independent test**: the planned infrastructure has the evaluator on the default judge model with the rubric file;
the file contains the code's rule; the homemade judge prompt is unchanged; a run scores summaries with it.

- [X] T010 [US3] `quickread/judge.py`: `RULE` constant used by `verdicts` (prompt text unchanged). Tests in `tests/test_judge.py`: the full prompt text pinned; `infra/qa/judge_rubric.txt` contains `judge.RULE`, `{context}` and `{assistant_turn}`
- [X] T011 [US3] `infra/qa/judge_rubric.txt` (new; research R7); `infra/qa/main.tf` build role `bedrock-agentcore:Evaluate` on `*` (research R8); `infra/qa/tests/plan.tftest.hcl` (Evaluate on `*` and no other AgentCore action); checkov skip reason
- [X] T014 [US3] Second PR, after the owner applies `infra/ci`: `infra/ci/main.tf` deploy-role `bedrock-agentcore:CreateEvaluator` on `*` with `aws:RequestTag/App = quickread-qa` and its assertion in `infra/ci/tests/ci.tftest.hcl`; `infra/qa/main.tf` `aws_bedrockagentcore_evaluator.quickread_faithfulness` (TRACE, numerical 0 Unsupported / 1 Supported, `var.qa_judges[0]`, temperature 0, instructions `file("judge_rubric.txt")`), CodeBuild variables `AGENTCORE_EVALUATOR_ID` and `AGENTCORE_EVALUATOR_ARN` (the ARN for specs/024-agentcore-optimization recommendations), build role `bedrock:InvokeModelWithResponseStream` on the model ARNs; `infra/qa/outputs.tf` (`agentcore_evaluator_id`, `agentcore_evaluator_arn`); `infra/qa/tests/plan.tftest.hcl` (evaluator level, model and instructions; both variables)

## Phase 6: Polish

- [X] T012 [P] Pointers: `.claude/rules/evals.md` (one line on `--agentcore`), `specs/006-observability-evals/contracts/evals.md` and `specs/016-qa-dashboard/contracts/qa-api.md` to this feature's contracts
- [X] T013 `UV_PYTHON=3.13 make check` passes; `/ponytail-review` on the diff, fix every must-fix

## Dependencies

T001 before T002 and T005. T002 and T003 before T004. T004 before T005 and T006. T005 before T007. T006 before T009
(the block the page reads). T010 before T011 (the rule the file must contain). US1 and US2 ship together (the
comparison is the slide); US3's code ships with them, its evaluator (T014) in a second PR once the deploy role may
create it (research R8).

## Parallel examples

- T003 next to T002 (different functions, same new file: one at a time in practice); T008 next to T005-T007;
  T010 and T011 next to US2; T012 any time.

## Implementation strategy

Two PRs: everything but T014, then T014 after the owner applies `infra/ci`. MVP order if cut: US1 (AgentCore scores in the report), US2 (pairs, cost, the QA switch and page), US3 (the
custom evaluator). The PR states that AgentCore results are unverified live until the first QA run with AgentCore on,
that the eval gate does not run them (`--stack`), and the expected cost of a run with the switch on.
