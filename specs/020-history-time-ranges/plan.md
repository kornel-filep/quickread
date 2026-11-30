# Implementation Plan: History time ranges

**Branch**: `claude/project-thread-5pv21q` | **Date**: 2026-11-30 | **Spec**: [spec.md](spec.md)

## Summary

`GET /api/history` takes `from` and `to` (ISO 8601 with an offset) instead of `days`. The app parses them, refuses bad
ranges with a 400, and passes the UTC days (partition pruning, production) and the exact UTC times (eval points, via
`from_iso8601_timestamp(ts)`) to the two fixed Athena queries as execution parameters it formatted itself. The history
page replaces the Period drop-down with a segmented row of preset buttons (1h, 24h, 7d, 30d, 90d, 1y) plus Custom, which
opens two native `datetime-local` inputs and Apply. A line under the title states the period in local time with the time
zone name. Tooltips, the table and chart axes format times with `Intl.DateTimeFormat` in the browser's zone; axes show
times of day when a chart spans under two days. No new dependency, no infra change.

## Technical Context

**Language/Version**: Python 3.13 (QA Lambda), TypeScript + React 19 (QA app)
**Primary Dependencies**: existing only (boto3 Athena, shadcn/ui Button, lucide-react). No new dependency.
**Storage**: quality ledger (S3 + Glue + Athena), read only, unchanged schema
**Testing**: pytest (`tests/test_qa.py`), Vitest + Testing Library (`web/qa/src/App.test.tsx`); `make check`
**Target Platform**: QA Lambda behind CloudFront, evergreen browsers
**Project Type**: web app (existing `qa/` + `web/qa/`)
**Performance Goals**: same two queries as today; a narrower range scans less (partition pruning by `dt`)
**Constraints**: CSP unchanged; no user text in SQL; times in the browser's zone
**Scale/Scope**: one page, one API route

## Constitution Check

- **I. Spec-driven**: spec, plan, tasks committed with the code. PASS
- **II. Smallest complete change**: one parser function, two SQL predicates, one segmented control built from the house
  Button, native date-time inputs instead of a date-picker library, formatting with the platform `Intl`. `days` is
  replaced rather than kept beside `from`/`to` (only this page calls it). PASS
- **III. Serverless-first**: unchanged Lambda + Athena. PASS
- **IV. OpenTofu**: no resource change. PASS
- **V. Safety and tests**: the range is validated at the API boundary (offset required, ordered, ≤ 730 days) and only
  app-formatted values reach Athena as execution parameters; tests cover parsing, refusals, the query parameters, presets,
  the custom form's validation and local-time display. PASS
- **VI. Observable**: no new outcome; Athena failures already return 502 and are logged. Ledger query and prompt unchanged,
  so no eval change. N/A

Post-design re-check: PASS (no change).

## Project Structure

### Documentation (this feature)

```text
specs/020-history-time-ranges/
├── spec.md, plan.md, research.md, data-model.md, quickstart.md, tasks.md
├── contracts/qa-api.md
└── checklists/requirements.md
```

### Source Code

```text
qa/app.py                   # period(query) parser; history(start, end); SQL range predicates
tests/test_qa.py            # range parsing, refusals, query parameters
web/vite.config.ts          # tests run in Europe/Budapest (deterministic local-time assertions)
web/qa/src/time.ts          # NEW: presets, local formatters, datetime-local <-> ms
web/qa/src/History.tsx      # segmented presets, Custom form, period summary, local times
web/qa/src/Trend.tsx        # axis labels in local time (time of day under two days); daily charts keep dates
web/qa/src/types.ts         # History response: from, to
web/qa/src/App.test.tsx     # presets, custom range, local time
specs/016-qa-dashboard/contracts/qa-api.md  # history row points to this feature's contract
```

**Structure Decision**: existing layout; formatting helpers in one small module next to the page that uses them.

## Complexity Tracking

None.
