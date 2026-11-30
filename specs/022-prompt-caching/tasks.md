# Tasks: Prompt caching for the agents

**Input**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [data-model.md](data-model.md),
[contracts/](contracts/), [quickstart.md](quickstart.md). Tests are included: constitution V requires a test for new
logic.

## Phase 1: Setup

None: no new project, dependency, AWS resource or OpenTofu change.

## Phase 2: Foundational

- [X] T001 `quickread/metering.py`: `PRICES` as (input, output, cache read, cache write) with `None` for a cache price not on record, Frankfurt Nova prices and `nova-micro` (research R5); `cost()` prices each bucket and charges the input price for a missing cache price; `Metered.converse` counts `cacheReadInputTokens` and `cacheWriteInputTokens`; `add()` takes two- or four-count lists; `add_usage()` reads missing cache keys as 0; `usage()` returns the four keys (data-model.md Token usage.in, Token usage.cache_read, Token usage.cache_write, Token usage.out). Tests in `tests/test_metering.py`; update the expected usage and cost in `tests/test_main.py`

## Phase 3: User Story 1 - Agents reuse the unchanged start of every conversation (P1)

**Independent test**: a run's model calls carry cache points after the system prompt and on the last two user
messages only, the stored conversation has none, and the run's usage counts cached tokens.

- [X] T002 [US1] `quickread/agents.py`: `CACHE` from `PROMPT_CACHE` (data-model.md Prompt caching setting, `quickread.agents` `CACHE`), `CACHE_POINT`, `caches(model)` (Nova and `claude-` ids, research R2), `cached(system, messages)` marking a copy (research R1); `run()` sends marked calls when `CACHE and caches(MODEL)`, resends unmarked and stays unmarked after a refused marked call with span event `prompt_cache_refused` (research R6), sums cache read and write tokens, sets the span attributes of contracts/telemetry.md; `converse()` meters Claude's four counts. Tests in `tests/test_agents.py`: placement on system and the last two user messages, `messages` and the topic chat's `SESSIONS` left unmarked, no marks with `CACHE` off or another model, the malformed-output retry keeps the earlier mark, the fallback and its scope, other errors still raise
- [X] T003 [P] [US1] `quickread/claude.py`: `request()` turns a `cachePoint` into `cache_control` on the block before it (system: one marked text block only when marked), `response()` maps `cache_read_input_tokens` and `cache_creation_input_tokens` (research R3). Tests in `tests/test_claude.py`
- [X] T004 [P] [US1] `tests/test_obs.py`: the `invoke_agent` span reports all input tokens as `gen_ai.usage.input_tokens` plus the two cache attributes (contracts/telemetry.md)
- [X] T005 [US1] `evals/live.py`: `usage_rows` (all input, cached read, cached written, out, guardrail units, cost; contracts/usage.md), report `prompt_cache` (data-model.md Prompt caching setting, live eval report `prompt_cache`), the header line prints the setting, `--stack` with `PROMPT_CACHE=off` refused (exit 2), docstring. Tests in `tests/test_evals.py`

## Phase 4: User Story 2 - Compare a run with and without caching on the QA dashboard (P1)

**Independent test**: a run started without touching the switch records caching on; one with it off records off; an
old build shows not recorded; a non-boolean value is refused.

- [X] T006 [US2] `qa/app.py`: `check_run` refuses a non-boolean `prompt_cache` (data-model.md Prompt caching setting, QA run request `prompt_cache`), `start_run` passes `PROMPT_CACHE=on|off` (data-model.md Prompt caching setting, CodeBuild build environment `PROMPT_CACHE`), `run_view` returns `prompt_cache` true, false or null (data-model.md Prompt caching setting, QA run view `prompt_cache`). Tests in `tests/test_qa.py`
- [X] T007 [P] [US2] `scripts/qa_run.sh`: `PROMPT_CACHE` in the header comment and the live-evals log line; the run-script test in `tests/test_qa.py` sees `PROMPT_CACHE` reach `evals/live.py`
- [X] T008 [US2] `web/qa/src/types.ts` (`Run.prompt_cache`), `web/qa/src/Runs.tsx` ("Prompt caching" checkbox, checked by default, sent as `prompt_cache`; list line shows caching on or off), `web/qa/src/Run.tsx` (shared `cacheText`, a "Prompt caching" row), `web/qa/src/Compare.tsx` (setup row "Prompt caching"; contracts/qa-api.md UI). Tests in `web/qa/src/App.test.tsx`

## Phase 5: User Story 3 - See what a production digest costs (P2)

**Independent test**: a daily run whose agents answered records their tokens and cost; a failed call records zeros
and still sends the email; the history page charts the digest agent cost from its first recorded day.

- [X] T009 [US3] `quickread/daily.py`: a never-raising helper that turns an agent answer's `usage` into the five keys per agent (data-model.md Daily run metrics), `episode()` also returns the podcast answer, the run metrics and EMF line carry the ten keys (cost unit `None`). Tests in `tests/test_daily.py`: answered, failed call, odd usage block, podcast skipped
- [X] T010 [US3] `qa/app.py`: `PRODUCTION_SQL` adds the `run` branch with `element_at(metrics, 'DigestCostUsd')`, `MEASURES["run"]` = "Digest agent cost (USD)" (data-model.md Production measure). Tests in `tests/test_qa.py`

## Phase 6: Polish

- [X] T011 [P] `specs/006-observability-evals/contracts/telemetry.md` (span attributes, event, the ten metrics), a pointer from `specs/016-qa-dashboard/contracts/qa-api.md` and `specs/014-eval-gate-redteam/contracts/gate.md` to this feature's deltas, one line on `PROMPT_CACHE` in `.claude/rules/evals.md`
- [X] T012 `UV_PYTHON=3.13 make check` passes; `/ponytail-review` on the diff, fix every must-fix

## Dependencies

T001 before T002 and T005 (meter shape). T002 before T004 and T005. T005 before T007 (the report field the run page
reads). T006 before T008. US3 needs T001 (the runtime's usage shape) only. US1 and US2 ship together (the comparison
slide); US3 can follow in the same PR.

## Parallel examples

- T003 and T004 next to T002 (different files); T007 next to T006; T011 any time after T002.

## Implementation strategy

One PR, as the spec's three stories share the meter. MVP order if cut: US1 (caching and its numbers), US2 (the
switch and the comparison), US3 (the production line). Before the PR: the temporary spike commits leave the branch,
and the PR says that live scores come from the eval gate and that Nova cost estimates step up by about 30% with the
Frankfurt prices.
