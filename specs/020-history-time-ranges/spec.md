# Feature Specification: History time ranges

**Feature Branch**: `claude/project-thread-5pv21q` | **Created**: 2026-11-30 | **Status**: Draft

**Input**: Kornel (via the project chat): on the history page of the QA dashboard (quickread-qa.kfilep.me,
specs/016-qa-dashboard), add presets for the last hour, last day, last week and 30 days (keep other sensible ones), plus a
custom date and time range picker. Show times in Kornel's local time (Europe/Budapest). The page is used in a talk demo,
so it should look good.

**Today**: a "Period" drop-down offers the last 30, 90 or 365 days (default 90). The server accepts whole days only and
counts from a UTC date. Eval times in tooltips and the table are printed as raw UTC (`2026-11-27 10:00`); chart axes show
UTC month-day.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Pick a preset period (Priority: P1)

Kornel picks one of Last hour, Last 24 hours, Last 7 days, Last 30 days, Last 90 days or Last year from a row of
buttons above the charts. The charts and the table show only the quality records of that period, counted back from now.

**Why this priority**: it is the request. On stage, "the run I started a minute ago" (last hour) and "the trend this
month" (30 days) are the two views the talk switches between.

**Independent Test**: pick Last hour; only eval points from the last 60 minutes are shown, and the page says which period
it shows.

**Acceptance Scenarios**:

1. **Given** the history page opens, **When** it loads, **Then** Last 30 days is selected and the period's start and end
   are shown in local time with the time zone name.
2. **Given** any preset, **When** Kornel picks it, **Then** the charts reload for exactly that period ending now, and the
   picked preset is marked as selected (not by colour alone).
3. **Given** a preset already selected, **When** Kornel picks it again, **Then** the period is recomputed up to the
   current time (a refresh).

---

### User Story 2 - Choose a custom date and time range (Priority: P1)

Kornel picks Custom, enters a start and an end date and time in local time, and applies them. The charts show that range.

**Why this priority**: it is the request; it lets the talk zoom into the minutes around a specific run or a past day.

**Independent Test**: pick Custom, enter 27 Nov 2026 09:00 to 27 Nov 2026 12:00, apply; the page shows that range and
requests exactly it.

**Acceptance Scenarios**:

1. **Given** Custom is picked, **When** the inputs appear, **Then** they are pre-filled with the period currently shown.
2. **Given** a start that is not before the end, or a range longer than two years, **When** Kornel applies it, **Then**
   an inline message says what is wrong and nothing is requested.
3. **Given** a valid range, **When** applied, **Then** the charts reload for it and Custom stays selected.

---

### User Story 3 - Read every time in local time (Priority: P2)

Every time on the page (period summary, chart axes, tooltips, the table) is in Kornel's local time, and the page names
the time zone, so "the 07:00 run" on screen is 07:00 in Budapest.

**Why this priority**: UTC times confuse an audience in Budapest and make "the run I just started" hard to find.

**Independent Test**: with the browser in Europe/Budapest, an eval recorded at 10:00 UTC on 27 Nov shows as 11:00.

**Acceptance Scenarios**:

1. **Given** an eval point recorded at `2026-11-27T10:00:00+00:00`, **When** shown in Europe/Budapest, **Then** the
   tooltip and the table say 27 Nov 2026, 11:00.
2. **Given** a period shorter than two days, **When** charts render, **Then** their axes show times of day, not only
   dates.

### Edge Cases

- No records in the period (common for Last hour): the page says so and names the period.
- Production measures are kept per day: a period shorter than a day shows the days it touches, and the page says the
  production charts are per day.
- The ledger read fails or is slow: the existing error with Try again stays.
- Malformed, missing or reversed range sent to the server directly: refused with a reason, nothing is queried.
- Daylight-saving changes: the browser's own time zone rules apply.

## Requirements *(mandatory)*

- **FR-001**: Presets Last hour, Last 24 hours, Last 7 days, Last 30 days (default), Last 90 days and Last year.
- **FR-002**: A Custom option with start and end date-time inputs in local time and an Apply action; start must be before
  end and the range at most 730 days.
- **FR-003**: The server returns eval points recorded within the exact range and production measures for the days the
  range touches; it accepts any start and end with a time zone offset, refuses malformed, offset-less, reversed or longer
  than 730-day ranges with a 400, and defaults to the last 30 days.
- **FR-004**: All times shown on the page are in the browser's local time zone, whose name is shown with the period.
- **FR-005**: Range values reach the query only after the server has parsed and re-formatted them (never raw user text).

## Success Criteria *(mandatory)*

- **SC-001**: Switching between any two presets takes one click and the new charts appear within the existing ledger
  query time (under 25 seconds, usually a few).
- **SC-002**: A custom range is set in under 30 seconds with three interactions or fewer after opening Custom.
- **SC-003**: No time on the page is shown in UTC when the browser is in Europe/Budapest.

## Assumptions

- "Local time" is the browser's time zone; on Kornel's Mac that is Europe/Budapest. Forcing Budapest regardless of the
  browser would disagree with the native date-time inputs, so it is not done.
- The 90-day and one-year presets are the "other sensible ones" kept from today's 90 and 365 days.
- Production measures stay per day (the ledger's `day`); hourly production buckets are out of scope.
- The selected period is not kept in the address or across reloads (not asked for).
- No new dependency: native date-time inputs, the existing button and chart components.
