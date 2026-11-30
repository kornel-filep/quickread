# Implementation Plan: Prompt caching for the agents

**Branch**: `claude/project-thread-u4g2fx` | **Date**: 2026-11-30 | **Spec**: [spec.md](spec.md)

## Summary

`agents.run` sends each model call with cache points (`{"cachePoint": {"type": "default"}}`) after the system prompt
and at the end of the last two user messages: the earlier one is where the previous call wrote the cache, the last one
writes it for the next call (research R1). The points go on copies made for the call, so `messages` (and the topic
chat's stored sessions) never hold one. Only Nova models on Bedrock and Claude models on the Anthropic API get them;
`claude.py` turns them into Claude's `cache_control` markers. `PROMPT_CACHE=off` in the environment turns caching off
for one process (a live eval run, a QA dashboard run); it is on everywhere else. If a provider refuses the marked
request, the run sends it again unmarked and finishes without caching, so caching can never fail a run (R6).

Metering counts four token buckets per model (input at the full rate, cache read, cache write, output) and prices
each at its own list price, Frankfurt prices for Nova (R5). The live eval report records `prompt_cache` and two new
info rows; the QA dashboard gets a "Prompt caching" switch (default on) that becomes the build's `PROMPT_CACHE`, and
shows it in the run list, run page and comparison. The agent span records cached tokens with the GenAI attribute names.
The daily run copies the digest and podcast agents' usage from their runtime answers into its run metrics (EMF and the
quality ledger), and the QA history page charts the digest agent's daily cost.

## Technical Context

- **Python 3.13** (runtime, Lambdas, eval runner, QA Lambda), React 19 + the dashboard's shadcn kit (`web/qa`),
  POSIX `sh` (`scripts/qa_run.sh`). Tests: pytest with the existing fakes (`tests/test_agents.py`, `test_obs.py`,
  `test_claude.py`, `test_metering.py`, `test_daily.py`, `test_qa.py`, `test_evals.py`, `test_main.py`), vitest +
  Testing Library (`web/qa/src/App.test.tsx`).
- **Providers**: Bedrock Converse (`cachePoint` blocks in `system` and `messages`; usage `cacheReadInputTokens`,
  `cacheWriteInputTokens`, with `inputTokens` the uncached rest) and the Anthropic Messages API (`cache_control` on a
  block; usage `cache_read_input_tokens`, `cache_creation_input_tokens`). Research R1-R4.
- **Switch**: environment variable `PROMPT_CACHE` (`off` turns caching off; unset or anything else is on), read once
  by `quickread/agents.py`. The QA run passes it as a CodeBuild environment override, like `LABEL` today.
- **Where cost lands**: live report rows and `usage` (QA run page, comparison, PR gate summary); the runtime's
  `usage` answer (since specs/017) copied into the daily run's metrics (EMF namespace `QuickRead`, ledger suite `run`);
  `PRODUCTION_SQL` in `qa/app.py`.
- **Constraints**: no change to prompts, tools, validation, retries or limits; at most 3 cache points per request
  (providers allow 4); nothing stored with a mark; no new dependency, AWS resource, IAM permission or OpenTofu change.
- **Unverified live** (the AgentCore spike that would have probed it needs the owner's typed go on his Mac): Nova's
  handling of a cache point after tool results and of a prefix over its 20K-token cache limit. The refusal fallback
  (R6) makes both safe; the PR's eval gate runs the deployed agents with caching on and shows the cached tokens.

## Constitution Check

- **I Spec-driven**: spec, plan, research, data model, contracts, quickstart and tasks ship in the PR.
- **II Smallest change**: one helper that marks a copy of the request, a model check, a refusal fallback in the loop
  that already retries malformed turns, two more buckets in the existing meter, one environment variable instead of a
  new flag or setting, one checkbox, one SQL branch. No new dependency, service or abstraction.
- **III Serverless**: no new resource; caching lowers the per-run model cost.
- **IV IaC**: no infrastructure change. The build override needs no project change (CodeBuild accepts new names, as
  `LABEL` and `PROMPTS_KEY` already show).
- **V Safety and tests**: the QA API refuses a non-boolean `prompt_cache`; the stored conversation never gets a mark
  (tested, including the topic chat's sessions); usage extraction in the daily run cannot raise (zeros instead), so a
  missing or odd usage block never fails the run or triggers the failure email after the digest went out. Tests for
  mark placement, non-mutation, the model check, the fallback, the Claude mapping, metering and pricing, span
  attributes, daily metrics and the QA switch.
- **VI Observable**: span attributes `gen_ai.usage.cache_read.input_tokens` and
  `gen_ai.usage.cache_creation.input_tokens` (input tokens stay the total, as the conventions define it); ten new EMF
  run metrics in `specs/006-observability-evals/contracts/telemetry.md`; an event on the span when a provider refuses
  the marks. No new alarm: a cost change is a trend to read, not an incident. Golden cases: none, because caching
  changes billing, not the model's input or output, so no case can fail before and pass after (FR-011); the eval
  gate's baseline and the with-and-without QA comparison are the regression check.

Post-design re-check: no violation.

## Project Structure

### Documentation (this feature)

```text
specs/022-prompt-caching/
├── spec.md, plan.md, research.md, data-model.md, quickstart.md
├── contracts/usage.md       runtime answer, live report: cache buckets, rows, prompt_cache
├── contracts/qa-api.md      run request and run view prompt_cache; history measure
├── contracts/telemetry.md   span attributes, run metrics, PROMPT_CACHE
├── checklists/requirements.md
└── tasks.md                 (/speckit-tasks)
```

### Source code (changed only)

```text
quickread/agents.py      CACHE, cache points on a copy of each request, model check, refusal fallback, span attributes
quickread/claude.py      cachePoint -> cache_control; cache usage back into Converse names
quickread/metering.py    four buckets per model, cache prices, Frankfurt Nova prices
quickread/daily.py       digest and podcast agent tokens and cost in the run metrics; episode() returns the answer
evals/live.py            usage rows for cached tokens, report prompt_cache, PROMPT_CACHE=off refused with --stack
qa/app.py                prompt_cache on run start (validate, PROMPT_CACHE override) and run view; history measure
scripts/qa_run.sh        PROMPT_CACHE in the header comment and the log line
web/qa/src/{types.ts,Runs.tsx,Run.tsx,Compare.tsx,App.test.tsx}
tests/test_{agents,obs,claude,metering,daily,qa,evals,main}.py
specs/006-observability-evals/contracts/telemetry.md (attributes, metrics), .claude/rules/evals.md (one line)
```

**Structure decision**: the existing single repository layout; every change sits in the module that already owns it.

## Complexity Tracking

No constitution violation. Two additions a reviewer could question:

| Addition | Why | Simpler option rejected |
|---|---|---|
| Second message cache point (the previous user message) | Bedrock documents the look-back to earlier cache entries for Claude only; on Nova a later call reads the cache only at a point that sits where an earlier call wrote one (R1) | one point at the end of the conversation: on Nova each call would write a new entry and never read the last one |
| Unmarked resend when a provider refuses the marks | Nova's behaviour after tool results and past its 20K cache limit is undocumented and not yet probed live; a refused request must not cost the day's digest (SC-005) | no fallback: a provider refusal would turn into a fallback digest; checking token counts before each call: guesses the limit's behaviour |
