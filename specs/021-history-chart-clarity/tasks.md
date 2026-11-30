# Tasks: History chart clarity

**Input**: [spec.md](spec.md), [plan.md](plan.md), [research.md](research.md), [data-model.md](data-model.md),
[contracts/qa-api.md](contracts/qa-api.md)

## Phase 1: Setup

None (existing app, no new dependency).

## Phase 2: Foundational (the bar reaches the page)

- [X] T001 Keep `op` and `bar` (data-model.md `Ledger record.op`, `Ledger record.bar`) in `FIELDS` and in `from_report` metric rows in quickread/ledger.py; test in tests/test_ledger.py
- [X] T002 [P] Add Glue columns `bar` (double) and `op` (string) to the ledger table in infra/ledger.tf
- [X] T003 Select `bar, op` in `EVALS_SQL` and add `op`/`bar` to production rows (`>=` 0.8 for live_judge, from the `live-quality` alarm) in qa/app.py (data-model.md `EvalPoint`, `ProductionPoint`); update tests/test_qa.py
- [X] T004 [P] Add `op`, `bar` to `EvalPoint` and `ProductionPoint` in web/qa/src/types.ts

## Phase 3: User Story 1 - See the differences between runs (P1)

**Independent test**: "topic chats exact" values 0.68–1.0 → axis ~0.6–1, zoomed indicator, even run columns.

- [X] T005 [US1] Export a pure `domain(values)` helper (research.md R2: nice step, 0..1 clamp, equal values include 0, `zoomed` flag) in web/qa/src/Trend.tsx with unit tests in web/qa/src/App.test.tsx
- [X] T006 [US1] Draw fitted gridlines/ticks, the break mark and "zoomed a–b" text, and the dashed labelled bar line (skipped for "(info)" metrics) in web/qa/src/Trend.tsx
- [X] T007 [US1] Space eval runs in even columns by distinct time (prop `byRun`), first/last run time labels and run count; production keeps the time axis, in web/qa/src/Trend.tsx
- [X] T008 [US1] Pass each metric's latest bar to its chart, add the Bar column to the table in web/qa/src/History.tsx

## Phase 4: User Story 2 - Tell each point's source (P1)

**Independent test**: Manual off → live eval charts disappear; tooltip names "Manual (QA run tool)".

- [X] T009 [US2] Source table (data-model.md `Source`) and a marker `path` per shape; draw every point with its source shape, name the chart's sources under the title, source label in tooltips, in web/qa/src/Trend.tsx
- [X] T010 [US2] Source toggle row (shape glyph, `aria-pressed`, check/cross), filter evals and production by it, hide empty charts, an "everything hidden" message, source label in the table, in web/qa/src/History.tsx
- [X] T011 [US2] Page tests: shapes/labels, toggling Manual off, unknown source → Other, in web/qa/src/App.test.tsx

## Phase 5: User Story 3 - Clear model series (P2)

**Independent test**: highlighting a fourth model replaces the oldest pick and takes its colour.

- [X] T012 [US3] Export pure `togglePick(picks, model)` (data-model.md `Model picks`) in web/qa/src/Trend.tsx; replace `seriesStyle` with a series → colour map, uncoloured series as small grey context dots without a line
- [X] T013 [US3] Model legend as toggles (default the first three present models in allowed order) in web/qa/src/History.tsx; tests for FIFO replacement and stable colours in web/qa/src/App.test.tsx

## Phase 6: User Story 4 - As many charts per row as fit (P2)

- [X] T014 [US4] Chart grids use `repeat(auto-fill, minmax(18rem, 1fr))` in web/qa/src/History.tsx; the history page (header and main) widens from 64 rem to 100 rem in web/qa/src/App.tsx so SC-003 (four or more per row at 1600 px) holds

## Phase 7: Polish

- [X] T015 Contract notes: specs/010-quality-ledger/contracts/ledger.md, specs/016-qa-dashboard/contracts/qa-api.md
- [X] T016 `make check`; render on the deployed QA dashboard (light and dark, 375 px and wide) and fix collisions; `/ponytail-review`

## Dependencies

T001 → T003 → T004 → US1–US3. US1 and US2 both edit Trend.tsx and History.tsx: do them in order (T005–T011), then US3, US4.
No parallel story work (shared files); T002 and T004 can go beside T001/T003.

## Implementation strategy

MVP = Phase 2 + US1 + US2 (the talk needs both); US3 and US4 are small and ship in the same PR.
