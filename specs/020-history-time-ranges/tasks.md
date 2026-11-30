# Tasks: History time ranges

**Input**: design documents in `specs/020-history-time-ranges/` (plan, research, data-model, contracts/qa-api.md)

**Tests**: included (constitution V: new parsing and branching logic ships with tests).

## Phase 1: Foundational (blocks all stories)

- [X] T001 `period(query)` parser per contracts/qa-api.md (offset required, ordered, ≤ 730 days, default 30 days) and `history(start, end)` with the R2 predicates, 400 on refusal, in qa/app.py
- [X] T002 Tests: default range, explicit range with offsets, query parameters (days and times, app-formatted), refusals (missing, unparsable, naive, reversed, too long) in tests/test_qa.py
- [X] T003 [P] Run web tests in Europe/Budapest in web/vite.config.ts; `from`/`to` on the History type in web/qa/src/types.ts

## Phase 2: User Story 1 - Pick a preset period (P1)

**Goal**: one click per preset; the page states the period.
**Independent test**: pick Last hour; the request covers the last 60 minutes and the period line says so.

- [X] T004 [US1] Presets and local formatters (`PRESETS`, `when`, `zone`) in web/qa/src/time.ts
- [X] T005 [US1] Segmented preset group (aria-pressed), period summary with time zone, re-pick refreshes, default 30 days, empty message naming the period, in web/qa/src/History.tsx
- [X] T006 [US1] Tests: default request, preset switch, period line, empty state, in web/qa/src/App.test.tsx

## Phase 3: User Story 2 - Custom range (P1)

**Goal**: start/end date-time inputs with Apply, validated before requesting.
**Independent test**: 27 Nov 09:00 to 12:00 requests exactly that range in UTC.

- [X] T007 [US2] `toInput`/`fromInput` (datetime-local <-> ms) in web/qa/src/time.ts; Custom form (pre-filled, inline errors for reversed or > 730 days) in web/qa/src/History.tsx
- [X] T008 [US2] Tests: applied range request, reversed range refused without a request, in web/qa/src/App.test.tsx

## Phase 4: User Story 3 - Local time everywhere (P2)

- [X] T009 [US3] Local times in eval tooltips and the table in web/qa/src/History.tsx; axis labels per research R5 in web/qa/src/Trend.tsx
- [X] T010 [US3] Test: an eval at 10:00 UTC shows 11:00 in tooltip and table, in web/qa/src/App.test.tsx

## Phase 5: Polish

- [X] T011 Point the history row of specs/016-qa-dashboard/contracts/qa-api.md to this feature's contract
- [X] T012 Run `make check`; fix findings
- [ ] T013 Screenshots of the deployed page (light and dark, a preset and the custom picker), posted to the thread

## Dependencies

T001 → T002; T001, T003 → T005; T004 → T005 → T006; T005 → T007 → T008; T004 → T009 → T010.

## Parallel examples

T002 and T003 (different files); T009's Trend.tsx part beside T007.

## Implementation strategy

Server first (T001-T002), then the page story by story; one PR.
