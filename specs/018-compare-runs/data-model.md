# Data model: Compare eval runs side by side

No new store. Everything is derived in the browser from `RunDetail` (specs/016-qa-dashboard/data-model.md).

## Compared run

| Field | Source |
|---|---|
| `letter` | A..D by `run.started` ascending (no start time sorts last) |
| `color` | `var(--series-<n>)`, n = letter index + 1 |
| `run`, `reports` | `GET /api/runs/<id>` |
| `metrics` | `reports.live.metrics` then `reports.offline.metrics` (empty when the run wrote no report) |
| `error` | the load error, when the run could not be read; the run is then left out of rows and changes |

## Metric row

| Field | Rule |
|---|---|
| `name` | every metric name any run has, in first-seen order walking runs A..D |
| `cells` | per run: the run's metric `{value, op, bar, passed}` or nothing ("not run") |
| `info` | name ends with `(info)`: listed after the scored metrics; no met / missed mark, not counted in changes or "result differs" |
| `max` | 1 when every value and bar is within 0..1 and the row is not `info`; else the largest value or bar; 1 when that is 0 |
| `shared` | every loaded run has the metric |
| `differs` | not `info` and the runs that have it disagree on `passed` |
| `delta` (per cell after A) | `value - A.value` when A has the metric |

## Set-up row (differs marker)

Rows: Status, Evals, Model, Judge, Guardrail, Commit, When, Bars met. Marked as differing when the loaded runs disagree
on it; When is never marked (it always differs). Bars met = met / total over non-`info` metrics.

## Changes (per run after A)

Over metrics both the run and A have, not `info`: `newly missed` = A passed and the run did not; `newly met` = the
reverse; `compared` = how many such metrics.

## Notes

- Eval sets differ: the runs' `suites` (sorted) are not all equal.
- Judges differ: the runs' `judge` values are not all equal.
- Graded itself: a run whose `judge` equals its `model`.
