# Implementation Plan: History chart clarity

**Branch**: `claude/project-thread-bdmuvx` | **Date**: 2026-11-30 | **Spec**: [spec.md](spec.md)

## Summary

Eval reports already carry each metric's `op` and `bar`; the ledger starts keeping them (two new optional record fields
and Glue columns), and `GET /api/history` returns them on eval points, plus the live judge's alarm bar (0.8) on that
production measure. The history page's `Trend` chart fits its y-axis to the points and the bar with rounded ticks, marks
a zoomed axis (break mark + "zoomed a–b" text), draws the bar as a labelled dashed line, spaces eval runs evenly in time
order, and draws each point's source as a marker shape (production diamond, main square, manual circle, other
triangle). `History` adds one row of source toggles with the shape legend, turns the model legend into toggles that
colour at most three models (FIFO replacement, stable slots), lays charts out with `repeat(auto-fill, minmax(18rem, 1fr))`
and adds a Bar column to the table. No new dependency.

## Technical Context

**Language/Version**: Python 3.13 (ledger, QA Lambda), TypeScript + React 19 (QA app), OpenTofu 1.12 (Glue table)
**Primary Dependencies**: existing only (boto3, shadcn/ui Button, lucide-react). No new dependency.
**Storage**: quality ledger (S3 JSON Lines + Glue + Athena): two new nullable columns `bar` (double), `op` (string)
**Testing**: pytest (`tests/test_ledger.py`, `tests/test_qa.py`), Vitest + Testing Library (`web/qa/src/App.test.tsx`),
`tofu test`; `make check`
**Target Platform**: QA Lambda behind CloudFront, evergreen browsers, a projector at the talk
**Project Type**: web app (existing `quickread/`, `qa/`, `web/qa/`, `infra/`)
**Performance Goals**: same queries (two more selected columns); rendering ≤ 50 charts of ≤ a few hundred points
**Constraints**: dataviz palette: at most three categorical slots for dot charts (slots 1-3 validate all-pairs), status
colours not reused, identity never by colour alone; CSP unchanged
**Scale/Scope**: one page, one API field pair, one ledger field pair

## Constitution Check

- **I. Spec-driven**: spec, plan, tasks committed with the code. PASS
- **II. Smallest complete change**: the bar is recorded where it already exists (the report) instead of a second
  catalogue of bars; the chart stays one hand-written SVG component (no chart library); shapes are one `path` helper;
  layout is one CSS grid rule. No y-axis mode toggle, no persistence of toggles (not asked). PASS
- **III. Serverless-first**: unchanged Lambda + Athena. PASS
- **IV. OpenTofu**: Glue table gains two columns in `infra/ledger.tf`; the deploy role already manages that table (no
  new permission). PASS
- **V. Safety and tests**: no new input reaches SQL; ledger writes still never raise. Tests: ledger keeps op/bar, history
  returns them and the live judge bar, the y-domain helper (zoom, equal values, 0..1 clamp, counts), the FIFO model
  picker, source shapes/filter and the zoomed indicator in the page. PASS
- **VI. Observable**: no new outcome to alarm on; no prompt, tool, model, ranking or digest-validation change, so no eval
  change (the ledger only gains a column). N/A

Post-design re-check: PASS.

## Project Structure

### Documentation (this feature)

```text
specs/021-history-chart-clarity/
├── spec.md, plan.md, research.md, data-model.md, quickstart.md, tasks.md
├── contracts/qa-api.md
└── checklists/requirements.md
```

### Source Code

```text
quickread/ledger.py          # FIELDS + bar, op; from_report keeps them
infra/ledger.tf              # Glue columns bar (double), op (string)
qa/app.py                    # EVALS_SQL selects bar, op; production rows carry the live judge bar
tests/test_ledger.py         # bar/op recorded
tests/test_qa.py             # history returns bar/op; production bar
web/qa/src/types.ts          # EvalPoint, ProductionPoint: op, bar
web/qa/src/Trend.tsx         # fitted y-domain + zoom mark, bar line, run spacing, source shapes, colour map
web/qa/src/History.tsx       # source toggles + shape legend, model toggles (≤ 3 coloured), auto-fill grid, Bar column
web/qa/src/App.test.tsx      # page behaviour
specs/010-quality-ledger/contracts/ledger.md   # bar, op fields
specs/016-qa-dashboard/contracts/qa-api.md     # history row points here
```

**Structure Decision**: existing layout; chart maths stays in `Trend.tsx` (exported pure helpers, tested directly).

## Complexity Tracking

None.
