# Research: Compare eval runs side by side

## R1 Data source

- **Decision**: load each selected run with the existing `GET /api/runs/<id>`, in parallel, in the browser.
- **Rationale**: it already returns the run's set-up and both reports; at most four requests; no API or IAM change.
- **Alternatives**: a `GET /api/compare?ids=` endpoint (more code and tests for the same bytes); the Athena ledger
  (seconds per query, and it loses which run a record came from unless joined on time).

## R2 Chart form

- **Decision**: one row per metric, one thin horizontal bar per run (grouped bars), each row with its own 0..max scale;
  scores whose values and bar are within 0..1 use a fixed 0..1 scale. Each run's bar to meet is a tick on its bar.
- **Rationale**: the job is "compare runs within a metric" (dataviz: grouped bars for distinct series). Metrics mix
  scores, counts, tokens and dollars, so one shared axis would flatten most rows; small multiples with one scale each
  keep the rule "one axis per chart". A fixed 0..1 scale for scores stops 0.88 vs 0.90 from reading as empty vs full.
- **Alternatives**: a radar/spider chart (unreadable past five axes, area misleads); one grouped column chart (mixed
  units); a heatmap table (loses bar length, the most exact comparison).

## R3 Identity and colour

- **Decision**: runs lettered A..D oldest first, colours `--series-1..4` by letter, letter shown beside every bar and in
  the set-up table header; max four runs.
- **Rationale**: dataviz series ladder: four series on adjacent marks stay gate-safe with direct labels; colour follows
  the run, never its rank in a filtered view (filters hide rows, not runs). Validator results in plan.md.

## R4 What "better" means

- **Decision**: the summary counts met → missed ("newly missed") and missed → met ("newly met") per run against A on
  shared metrics that have a bar; the row shows the signed difference only, no green/red.
- **Rationale**: the bar's operator decides direction (`>=` higher is better, `== 0` lower is better); bar crossings are
  the objective signal and what the eval gate (specs/014) also uses. Status colours stay reserved for met / missed icons.

## R5 Address

- **Decision**: `/compare/<id>,<id>[,<id>,<id>]`, ids validated with the API's UUID pattern; the page sorts by start time,
  so the address order does not matter.
- **Rationale**: the app routes on `location.pathname` only (`usePath`); a path segment needs no query parsing and keeps
  CloudFront's SPA fallback working as for `/runs/<id>`.

## R6 Judge = model

- **Decision**: delete the refusal in `qa/app.py` `check_run`, in `evals/live.py` `main`, and the form's message and
  disabled state; flag self-judged runs in the comparison instead.
- **Rationale**: asked for; the allow-list still bounds the judge. Self-grading bias becomes something the talk can
  measure (same run, judge = model vs another judge) rather than a rule.
