# Implementation Plan: Compare eval runs side by side

**Branch**: `claude/project-thread-mdkfpr` | **Date**: 2026-11-30 | **Spec**: [spec.md](spec.md)

## Summary

A UI-only feature in the QA app (`web/qa/`, specs/016): the Runs list gets a tick box per run and a Compare button that
opens `/compare/<id>,<id>[,...]` (2 to 4 run ids). The new `Compare.tsx` page loads each run with the existing
`GET /api/runs/<id>`, letters the runs A..D oldest first, and shows (1) a set-up table with differing rows marked,
(2) a per-run "newly missed / newly met since A" summary, (3) notes for differing eval sets, judges and self-judged runs,
and (4) one row per metric with one horizontal bar per run on that metric's own scale, each run's bar to meet marked on
its bar, the value, a met / missed icon and the difference to A. A filter row picks all / shared / result differs.
The judge ≠ model rule is deleted from `qa/app.py`, `evals/live.py` and the run form. No infrastructure change.

## Technical Context

- **UI**: React 19 + Tailwind + the existing shadcn kit and lucide icons, as in `web/qa/src/*`. Bars are plain HTML/CSS
  (one value per bar, own scale per row); no chart library.
- **Data**: `RunDetail` from `GET /api/runs/<id>` (specs/016 contracts/qa-api.md), fetched with `api()` from
  `web/src/api.ts`, up to four in parallel. Report metrics: `{name, value, op, bar, passed}`; names ending
  `(info)` carry no real bar (`>= 0`).
- **Colours**: `--series-1..3` exist in `web/qa/src/qa.css`; add `--series-4` (palette slot 4, yellow) per theme. The
  four-slot set passes the dataviz validator in both themes on the adjacent pairlist (light worst CVD ΔE 11.6, dark
  11.7); light-mode contrast is below 3:1 for slots 2-4, so every bar carries its run letter and printed value (relief).
- **Backend**: delete one `if` in `qa/app.py` `check_run` and one in `evals/live.py` `main`; the API contract loses the
  "judge = model" refusal.
- **Testing**: vitest + testing-library with `mockApi` (`web/qa/src/App.test.tsx`), pytest `tests/test_qa.py`.
- **Constraints**: read-only page; no new endpoint, store, telemetry or infra.

## Constitution Check

- I: spec, plan, tasks, contracts in this PR.
- II: one new page component and small edits; reuses `api()`, `StatusBadge`, `when()`, the series colours, `Badge`,
  `Card`, `Alert`. No new dependency. Deletes two validation rules.
- III, IV: no AWS resource changes.
- V: the API still validates suites, models and judges against the allow-lists; run ids in the address are checked
  against the same UUID pattern as the API before any request. New logic (row building, diffs, changes) ships with tests.
- VI: no new agent, tool or model call; the comparison only reads existing reports. Eval bars unchanged. Allowing
  self-judging changes no default (production judge stays Nova Pro); the comparison flags self-judged runs.

Post-design re-check: passes, no deviations.

## Project Structure

### Documentation (this feature)

```text
specs/018-compare-runs/
├── spec.md
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/compare-ui.md
├── checklists/requirements.md
└── tasks.md
```

### Source Code (repository root)

```text
qa/app.py                     # check_run: drop judge == model refusal
evals/live.py                 # main: drop judge == model exit
tests/test_qa.py              # self-judged run is accepted
web/qa/src/App.tsx            # /compare/<ids> route
web/qa/src/Runs.tsx           # tick boxes + Compare; form no longer blocks judge == model
web/qa/src/Compare.tsx        # new: comparison page + pure helpers (rows, differs, changes)
web/qa/src/qa.css             # --series-4
web/qa/src/App.test.tsx       # selection, comparison, mixed runs, self-judged form
specs/016-qa-dashboard/contracts/qa-api.md, data-model.md   # judge ≠ model removed
```

## Complexity Tracking

None.
