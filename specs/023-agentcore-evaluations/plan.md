# Implementation Plan: AgentCore Evaluations next to the homemade evals

**Branch**: `claude/project-thread-u4g2fx` | **Date**: 2026-11-30 | **Spec**: [spec.md](spec.md)

## Summary

`evals/live.py --agentcore` scores the golden runs a second time with AgentCore Evaluations, on demand, in the eval
process. While the sections run, a recorder that stands in for `agents.run` keeps each golden case's conversation
(research R2). After the homemade checks, `evals/agentcore.py` turns every recorded case into OpenTelemetry GenAI span
documents (R3), adds the case's ground truth (reference summary, key facts, expected catalogue changes, pick
expectations, R5), and calls `Evaluate` for a fixed table of evaluators per section: Faithfulness, Correctness,
GoalSuccessRate, Helpfulness, ToolSelectionAccuracy and a custom evaluator built from QuickRead's own faithfulness rule
(R7). Results become informational rows (mean score per evaluator, agreement per pair, tokens, cost, seconds, and the
homemade judge's seconds) and an `agentcore` block in the report with per-case verdicts, the four agreement counts per
pair and the disagreeing cases with AgentCore's explanation (R6). Failures and a 10-minute limit only mark cases as not
scored (R10). Off by default; refused with `--stack`.

The QA dashboard gets an "AgentCore Evaluations" switch (build override `AGENTCORE`), shows it in the run list, run
page and comparison, and renders the pairs on the run page. `infra/qa` deploys the custom evaluator, whose
instructions file must contain `judge.RULE` word for word (a test), passes its id to the QA build, and allows the build
role to call `Evaluate`.

## Technical Context

- **Python 3.13** (eval runner, QA Lambda), React 19 + the dashboard's shadcn kit (`web/qa`), POSIX `sh`
  (`scripts/qa_run.sh`), OpenTofu with hashicorp/aws `~> 6.74` (`aws_bedrockagentcore_evaluator` since 6.51). Tests:
  pytest with botocore's service models and stubs, vitest + Testing Library, `tofu test` with mocked providers.
- **AWS APIs**: `bedrock-agentcore` `Evaluate` (data plane; botocore 1.44.12 ships it); the evaluator is created by
  OpenTofu, so the runner needs no control-plane call.
- **Where content comes from**: the eval process's own conversations; production code, spans and logs do not change
  (FR-010). `quickread/judge.py` only moves its faithfulness rule into a constant; the prompt it sends is unchanged.
- **Switches**: `--agentcore` (flag); `AGENTCORE=on|off` (QA build override, turned into the flag by `qa_run.sh`);
  `AGENTCORE_EVALUATOR_ID` (CodeBuild project variable from `infra/qa`; the same variable for local runs), and
  `AGENTCORE_EVALUATOR_ARN` next to it for specs/024-agentcore-optimization's recommendations.
- **Constraints**: informational only (FR-003); no new dependency; no change to golden cases, bars, the gate, the
  ledger schema or production roles; at most 10 targets per request; 8 requests at a time; 10-minute limit for the
  AgentCore part. The deploy role cannot create the evaluator yet (research R8): the evaluator ships in a second PR with
  the `infra/ci` grant, which the owner applies by hand before that PR merges.
- **Cost**: about $3 to $4 for all four sections (about 260 evaluations at list prices, research R9); nothing when off.
- **Unverified live**: the span format (R3), the evaluators' scales (R6) and the custom evaluator on Nova Pro. The
  spike that would probe them waits for the owner's typed go; the first QA run with AgentCore on is the live check, and
  a wrong guess shows as per-case reasons, never a failed run.

## Constitution Check

- **I Spec-driven**: spec, plan, research, data model, contracts, quickstart and tasks ship in the PR. The spec's
  trajectory wording changes to tool-call judging (research R5: the golden chats state outcomes, not tool paths).
- **II Smallest change**: one new eval-only module with a fixed evaluator table; the recorder swaps one function the
  way the runner already swaps `collect.fetch` and `memory.nearest`; one flag, one build override, one checkbox, one
  run-page section, one evaluator resource, two IAM statements. No new dependency, service or abstraction; no
  generator for the rubric file (a test instead).
- **III Serverless**: AgentCore Evaluations is a managed, pay-per-use service; one evaluator resource, nothing running.
- **IV IaC**: the evaluator, its environment variable and the permissions are OpenTofu in `infra/qa`, applied by the
  deploy on merge, planned by `tofu test`.
- **V Safety and tests**: the QA API refuses a non-boolean `agentcore`; `--stack` refuses `--agentcore`; only
  synthetic golden content goes to AWS (FR-010); every request and result failure is isolated per case with a total
  time limit (FR-009); tests for request validity against the service model, documents, ground truth, pass rule and
  agreement counts, failure and time-limit handling, the unchanged judge prompt, the rubric drift check, the refusals,
  the QA switch and pages, and the infrastructure plan.
- **VI Observable and evaluated**: the new scores, agreement rates, tokens, cost and times are report rows, so they
  reach the ledger and the history page with no schema change; the homemade evals, bars and gate stay as they are
  (FR-011). No golden case changes: the feature adds a grader, not agent behaviour. No production telemetry change and
  no alarm (eval-only, on demand).

Post-design re-check: no violation.

## Project Structure

### Documentation (this feature)

```text
specs/023-agentcore-evaluations/
├── spec.md, plan.md, research.md, data-model.md, quickstart.md
├── contracts/agentcore-input.md   Evaluate requests, span documents, message JSON
├── contracts/report.md            live report `agentcore` block, rows, gate and ledger
├── contracts/qa-api.md            run request and view `agentcore`, run page section, executor
├── checklists/requirements.md
└── tasks.md                       (/speckit-tasks)
```

### Source code (new or changed)

```text
evals/agentcore.py          new: capture, span documents, ground truth, section plan, Evaluate pool, pairs, rows, block
evals/live.py               --agentcore (refused with --stack), captures per case, homemade verdicts per case,
                            judge seconds and cost, AgentCore scoring at the end, report `agentcore`
quickread/judge.py          RULE constant (the prompt text stays byte-identical)
qa/app.py                   agentcore on run start (validate, AGENTCORE override) and in the run view
scripts/qa_run.sh           AGENTCORE=on -> --agentcore; log line
infra/qa/main.tf            Evaluate on *; second PR: evaluator resource, AGENTCORE_EVALUATOR_ID and _ARN, InvokeModelWithResponseStream
infra/qa/judge_rubric.txt   new: the evaluator's instructions ({context}, {assistant_turn}, judge.RULE)
infra/qa/outputs.tf         second PR: agentcore_evaluator_id, agentcore_evaluator_arn
infra/qa/tests/plan.tftest.hcl  permission assertion; second PR: evaluator and variable assertions
infra/ci/main.tf, infra/ci/tests/ci.tftest.hcl  second PR: deploy role CreateEvaluator on * with aws:RequestTag/App
web/qa/src/{types.ts,Runs.tsx,Run.tsx,Compare.tsx,App.test.tsx}
tests/test_agentcore.py     new; tests/test_{evals,judge,qa}.py
.claude/rules/evals.md, specs/006-observability-evals/contracts/evals.md, specs/016-qa-dashboard/contracts/qa-api.md
(pointers)
```

**Structure decision**: the existing single repository layout. The AgentCore code is eval-only, so it sits in
`evals/` next to the runner, out of the Lambda and runtime packages.

## Complexity Tracking

No constitution violation. Additions a reviewer could question:

| Addition | Why | Simpler option rejected |
|---|---|---|
| Recorder that stands in for `agents.run` | AgentCore needs each case's conversation and production spans carry none; `run` already appends every turn to its caller's list (R2) | an in-memory span exporter (no content, so the recorder is needed anyway); content in production spans (against the telemetry rules) |
| Two attribute pairs for prompt and response | AgentCore documents two lookups (generic convention, any-scope fallback) and the format is not probed live yet (R3) | one pair: a wrong guess leaves every trace-level judge without the answer until the next PR |
| Rubric file plus a drift test | OpenTofu needs the text at deploy time; the test keeps the code the source of truth (R7) | the judge Lambda reading a text file (packaging risk for the daily judge); a generator script |
