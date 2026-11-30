# Contract: run comparison (QA app UI) and the run API change

## Address

`/compare/<id>,<id>[,<id>[,<id>]]` on `quickread-qa.<domain>`. Each `<id>` matches `^[0-9a-f-]{36}$`; 2 to 4 distinct
ids. Anything else shows "Pick two to four runs to compare." with a link back to `/runs`. The Runs tab stays selected.

## Runs list

- Each run has a tick box labelled `Select run <first 8 of id>`. With four ticked, the others are disabled.
- `Compare (<n>)` button above the list; disabled under two ticks; opens the address above with the ids in tick order (the page sorts by start time).

## Comparison page (top to bottom)

1. Heading `Compare runs`, a line "A is the baseline; differences are against A."
2. Set-up table: one column per run (colour swatch + letter + link to `/runs/<id>`), rows per data-model.md; a
   differing row's label carries a `differs` badge.
3. Changes (list "Changes against A"): one card per run after A with `<letter> vs A`, `<k> shared metrics with a bar`,
   the `<n> newly missed` and `<m> newly met` counts, then `missed: <metric>` / `met: <metric>` lines.
4. Notes (only when they apply): eval sets differ; judges differ ("metrics marked (judge) were scored by different
   judges"); `<letter> graded itself (judge = model)`.
5. Filter row: `All metrics` | `Shared by every run` | `Met / missed differs` (radio group, default All).
6. Metric rows: name, then per run a line: letter, bar track (bar width = value / max, tick at bar / max when the metric
   has a bar), printed value, met / missed icon (`aria-label` "met" / "missed"; none for info), difference to A
   (`+0.120`, `−1`, or nothing). A run without the metric shows `not run`. Each line is focusable; hover or focus shows a
   tooltip: `<letter> · <model> · <value> · bar <op> <bar> met|missed · <delta> vs A`.

A run that fails to load: an alert `Run <first 8>: <error>`; the others still compare. A run with no reports appears in
the set-up table and shows `not run` on every row.

## API change (specs/016 contracts/qa-api.md)

`POST /api/runs` no longer refuses `judge == model`. `evals/live.py --model X --judge X` runs.
