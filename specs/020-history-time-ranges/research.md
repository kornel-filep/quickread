# Research: History time ranges

## R1. Range parameters: `from`/`to` instead of `days`

- **Decision**: `from` and `to` ISO 8601 with an offset; default the last 30 days when both are absent. Drop `days`.
- **Rationale**: "last hour" and custom ranges need sub-day precision; one shape for presets and custom keeps one code
  path. The client computes preset ranges from its clock, so "last hour" means the user's last hour.
- **Alternatives**: keep `days` and add `hours` (two modes, still no custom); keep `days` beside `from`/`to` (dead branch,
  only this page calls the route).

## R2. Which records a range selects

- **Decision**: eval points by exact time (`from_iso8601_timestamp(ts) BETWEEN ...`), production measures by the days the
  range touches (`dt BETWEEN start_day AND end_day`, UTC days). Both queries also prune partitions by `dt`.
- **Rationale**: production measures are per-day aggregates keyed by the digest day; backfilled records carry the
  backfill time in `ts` but the historical day in `dt`/`day`, so filtering production by `ts` would collapse history onto
  the backfill date. Eval records are written when the eval runs, so `ts` is their time.
- **Alternatives**: hourly production buckets (out of scope, spec Assumptions); filter both by `ts` (breaks backfill).

## R3. Time zone

- **Decision**: the browser's zone via `Intl.DateTimeFormat` (en-GB, 24-hour), zone name from
  `resolvedOptions().timeZone` plus the short offset name (e.g. "Europe/Budapest, CET").
- **Rationale**: native `datetime-local` inputs are in the browser's zone; forcing Europe/Budapest in labels would
  disagree with them on any other machine. Kornel's Mac is in Europe/Budapest.
- **Alternatives**: hard-coded `timeZone: "Europe/Budapest"` (inconsistent with inputs elsewhere).

## R4. Picker UI

- **Decision**: a segmented group of the house `Button` (`aria-pressed`) for presets and Custom; Custom reveals two native
  `datetime-local` inputs and Apply, validated in the browser before any request (the server validates again).
- **Rationale**: one click per preset, demo-friendly, keyboard and screen-reader friendly; no date-picker dependency.
- **Alternatives**: keep the drop-down (two clicks, hides the options on stage); a calendar library (new dependency).

## R5. Axis labels

- **Decision**: eval charts label their ends with date and time of day when the data spans under two days, else the date;
  production (daily) charts keep the UTC date of the day.
- **Rationale**: a daily value has no time of day; showing one would be wrong in any zone.
