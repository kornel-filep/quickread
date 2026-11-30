# Tasks: Compare eval runs side by side

**Input**: `specs/018-compare-runs/` (spec, plan, research, data-model, contracts/compare-ui.md, quickstart)
**Tests**: the constitution (V) requires a test for new logic; web tests in `web/qa/src/App.test.tsx`, API tests in
`tests/test_qa.py`.

## Phase 1: Setup

- [X] T001 Add `--series-4` (palette slot 4: light `#eda100`, dark `#c98500`) beside slots 1-3 in `web/qa/src/qa.css`

## Phase 2: Foundational

- [X] T002 Route `/compare/<ids>` to a new `Compare` page, Runs tab selected, in `web/qa/src/App.tsx` (contracts/compare-ui.md Address)

## Phase 3: User Story 1 - Compare runs metric by metric (P1) — MVP

**Goal**: tick 2-4 runs, open the comparison, one bar per run per metric on a shared row scale.
**Independent test**: two runs sharing metrics show two bars per metric with values, bars and the difference to A.

- [X] T003 [US1] Tick boxes per run (max four) and a `Compare (<n>)` button in `web/qa/src/Runs.tsx` (contracts/compare-ui.md Runs list)
- [X] T004 [US1] `Compare.tsx`: parse and validate the ids, load runs in parallel, letter and colour them per data-model.md Compared run.letter / Compared run.color, per-run load errors per data-model.md Compared run.error, in `web/qa/src/Compare.tsx`
- [X] T005 [US1] Metric rows per data-model.md Metric row.name / .cells / .info / .max / .delta: bar track, bar tick, value, met / missed icon, delta, "not run", hover and focus tooltip, in `web/qa/src/Compare.tsx`
- [X] T006 [US1] Web test: select two runs on the Runs list, open the comparison, check bars, values, deltas and tooltip, in `web/qa/src/App.test.tsx`

## Phase 4: User Story 2 - See what differs between the runs (P1)

**Goal**: set-up table with differing rows marked, changes since A.
**Independent test**: runs differing only in model mark only Model; a met → missed metric is listed as newly missed.

- [X] T007 [US2] Set-up table with `differs` badges (data-model.md Set-up row) and the changes lines (data-model.md Changes) in `web/qa/src/Compare.tsx`
- [X] T008 [US2] Web test for the differs badge and newly missed / newly met lines in `web/qa/src/App.test.tsx`

## Phase 5: User Story 3 - Compare runs that are not alike (P2)

**Goal**: mixed eval sets, judges and self-judged runs still compare, with notes and a filter.
**Independent test**: ranking-only vs all-suites shows "not run", the notes, and the filter narrows the rows.

- [X] T009 [US3] Notes (data-model.md Notes) and the All / Shared / Met-missed-differs filter (data-model.md Metric row.shared / .differs) in `web/qa/src/Compare.tsx`
- [X] T010 [US3] Web test: different suites and judges, a self-judged run, the filter, and an invalid address, in `web/qa/src/App.test.tsx`

## Phase 6: User Story 4 - A judge may be the model under test (P2)

**Goal**: self-judged runs can be started.
**Independent test**: same model for both in the form; Start run enabled; API returns 201.

- [X] T011 [P] [US4] Drop the judge == model refusal from `check_run` in `qa/app.py` and move the case in `tests/test_qa.py` from refused to accepted
- [X] T012 [P] [US4] Drop the judge == model exit from `main` in `evals/live.py`
- [X] T013 [US4] Drop the form's message and disabled state in `web/qa/src/Runs.tsx`; update the web test "will not start a run judged by its own model" in `web/qa/src/App.test.tsx`
- [X] T014 [P] [US4] Remove "judge ≠ model" from `specs/016-qa-dashboard/contracts/qa-api.md` and `specs/016-qa-dashboard/data-model.md`

## Phase 7: Polish

- [ ] T015 `UV_PYTHON=3.13 make check` passes
- [X] T016 Screenshots of the comparison (light and dark, desktop) with realistic report data for the PR, in `specs/018-compare-runs/screenshots/`
- [X] T017 README: one line on comparing runs in the QA dashboard section, `README.md`

## Dependencies

T001, T002 → US1 (T003-T006) → US2 (T007-T008) → US3 (T009-T010). US4 (T011-T014) is independent of US1-3.
T015-T017 last.

## Parallel opportunities

T011, T012 and T014 touch different files and can run alongside US1-US3.

## Implementation strategy

US1 is the MVP (comparison with bars). US2 adds the headline for the talk, US3 the robustness, US4 the rule removal.
All ship in one PR.

## Phase 8: Convergence

- [X] T018 Align `specs/018-compare-runs/contracts/compare-ui.md` with the built page: Compare opens the ids in tick order (the page sorts by start time), and the changes card shows newly missed, newly met and shared-metric counts with the metric names, per contracts/compare-ui.md (contradicts)
