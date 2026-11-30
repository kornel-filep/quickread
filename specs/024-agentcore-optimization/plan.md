# Implementation Plan: AgentCore Optimization with and without QuickRead's checks

**Branch**: `claude/project-thread-u4g2fx` | **Date**: 2026-11-30 | **Spec**: [spec.md](spec.md)

## Summary

`evals/live.py --recommend <agent>[:<signal>]` asks AgentCore Optimization for a better system prompt for one agent,
from this run's golden conversations. The specs/023 recorder captures the sessions (it now runs when either
`--agentcore` or `--recommend` is on). Right after the sections, the new `evals/optimize.py` sends the agent's prompt,
the span documents of its sessions (specs/023 `agentcore.documents`, at most 50 sessions) and one evaluator ARN to
`StartRecommendation` (research R2, R3); while AgentCore Evaluations grades the run, the job works, and afterwards it
is polled until it finishes or a 20-minute limit (R5). The signal comes from a fixed table per agent: AgentCore
built-in evaluators, or for the digest agent QuickRead's judge rubric as the specs/023 custom evaluator (R4). The
report gains a `recommendation` block (prompt, recommended prompt, explanation, status, error); no metric changes.

The QA dashboard gets "Recommend a prompt" (agent and signal; build override `RECOMMEND`), shows it in the run list,
run page and comparison, and renders the recommendation on the run page with its line difference and a button that
starts the follow-up run: the same settings, the recommended prompt as an edited prompt, AgentCore Evaluations on
(R9). Verification is that run and the existing comparison (R6). `infra/qa` lets the build role start and read
recommendations (R7).

## Technical Context

- **Python 3.13** (eval runner, QA Lambda), React 19 + the dashboard's shadcn kit (`web/qa`), POSIX `sh`
  (`scripts/qa_run.sh`), OpenTofu with hashicorp/aws `~> 6.74`. Tests: pytest with botocore's service model
  (`validate_parameters`), vitest + Testing Library, `tofu test` with mocked providers.
- **AWS APIs**: `bedrock-agentcore` `StartRecommendation`, `GetRecommendation` (data plane; botocore 1.44.12 ships
  both). No control-plane call, no new resource.
- **Where content comes from**: the eval process's own golden conversations, captured by specs/023's recorder;
  production code, prompts, spans and logs do not change (FR-010, SC-004).
- **Switches**: `--recommend <agent>[:<signal>]` (flag); `RECOMMEND=<agent>:<signal>` (QA build override, turned into
  the flag by `qa_run.sh`); `AGENTCORE_EVALUATOR_ARN` (CodeBuild project variable from specs/023's second PR; the same
  variable for local runs).
- **Constraints**: informational only (FR-004); no new dependency; no change to golden cases, bars, metrics, the gate,
  the ledger schema or production roles; one evaluator per request; at most 50 sessions and 20,000 spans; 15-second
  polls; 20-minute limit from the start, overlapping AgentCore scoring.
- **Cost**: the recommendation is free; AWS bills the evaluations it runs (cents with AgentCore's evaluators). A
  follow-up run costs what a run with AgentCore Evaluations on costs (about $3 to $4, specs/023).
- **Unverified live**: AgentCore taking specs/023's span documents as `sessionSpans`, the job's duration, whether the
  build role's permissions suffice for AWS to evaluate the traces (R7). The first QA run with a recommendation is the
  live check; a wrong guess shows as the block's error, never a failed run.

## Constitution Check

- **I Spec-driven**: spec, plan, research, data model, contracts, quickstart and tasks ship in the PR.
- **II Smallest change**: one new eval-only module (a signal table, start, poll); the recorder, span documents,
  client, prompt experiments, AgentCore Evaluations and the comparison page are reused as they are. One flag, one
  build override, one form control pair, one run-page section with one button, two IAM statements. No new
  dependency, service, resource or abstraction. The signal table is copied into the QA Lambda (which ships without
  `evals/`, as `SUITES` already is) with an equality test instead of a shared package.
- **III Serverless**: AgentCore Optimization is a managed, pay-per-use service; nothing new runs.
- **IV IaC**: the two permissions are OpenTofu in `infra/qa`, applied by the deploy on merge, planned by `tofu test`.
- **V Safety and tests**: the QA API and the runner refuse unknown agents and signals, sections without the agent and
  stack runs; only synthetic golden content and the prompts go to AWS (FR-010); every call is isolated with a total
  time limit (FR-005); a recommended prompt reaches only QA runs started by Kornel, never production (SC-004). Tests
  for request validity against the service model, session selection, every status and error path, the limit, the
  refusals, the QA field and run script, the run page and its follow-up request, and the infrastructure plan.
- **VI Observable and evaluated**: the recommendation is in the run's report and on the run page; a candidate is judged
  by the same golden evals, bars and AgentCore graders as any run, and the comparison shows the result. No metric,
  gate, ledger or golden case changes (FR-011): the feature proposes prompts, it does not change agent behaviour. No
  production telemetry change and no alarm (eval-only, on demand).

Post-design re-check: no violation.

## Project Structure

### Documentation (this feature)

```text
specs/024-agentcore-optimization/
├── spec.md, plan.md, research.md, data-model.md, quickstart.md
├── contracts/recommendation-request.md  StartRecommendation / GetRecommendation calls, errors, permissions
├── contracts/report.md                  live report `recommendation` block, console, gate and ledger
├── contracts/qa-api.md                  config `signals`, run request and view `recommend`, run page, executor
├── checklists/requirements.md
└── tasks.md                             (/speckit-tasks)
```

### Source code (new or changed)

```text
evals/optimize.py           new: SIGNALS, AGENT_SECTIONS, parse(), sessions(), start(), finish(), show()
evals/live.py               --recommend (refusals), recorder on with --agentcore or --recommend, start after the
                            sections, finish after AgentCore scoring, report `recommendation`
qa/app.py                   SIGNALS/AGENT_SECTIONS copy, config `signals`/`agent_sections`, recommend validation,
                            RECOMMEND override, run view `recommend`
scripts/qa_run.sh           RECOMMEND -> --recommend; header comment and log line
infra/qa/main.tf            build role StartRecommendation on *, GetRecommendation on recommendation/*; checkov reason
infra/qa/tests/plan.tftest.hcl  the two permissions and no other new AgentCore action
web/qa/src/{types.ts,Runs.tsx,Run.tsx,Compare.tsx,App.test.tsx}
tests/test_optimize.py      new; tests/test_{evals,qa}.py
.claude/rules/evals.md, specs/006-observability-evals/contracts/evals.md, specs/016-qa-dashboard/contracts/qa-api.md
(pointers); specs/023-agentcore-evaluations/tasks.md T014 (AGENTCORE_EVALUATOR_ARN next to the id)
```

**Structure decision**: the existing single repository layout. The optimization code is eval-only, so it sits in
`evals/` next to `agentcore.py`, whose recorder and span documents it uses.

## Complexity Tracking

No constitution violation. Additions a reviewer could question:

| Addition | Why | Simpler option rejected |
|---|---|---|
| Signal table copied into `qa/app.py` | the QA Lambda validates requests and fills the form, and its package has no `evals/` (R4) | importing `evals` (not packaged); a free-text evaluator field (a typo fails only after a 15-minute run) |
| Starting the job before AgentCore scoring and polling after | overlaps two waits of up to 10 and 20 minutes inside the build's 60-minute limit (R5) | start-and-wait after scoring (up to 30 minutes of waiting in a row) |
| One-click follow-up run | the comparison must change one setting; a prefilled form invites edits (R9) | a prefilled run form |
