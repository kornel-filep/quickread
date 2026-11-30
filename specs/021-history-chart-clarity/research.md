# Research: History chart clarity

## R1 Where the bar comes from
- **Decision**: record `op` and `bar` from each report metric in the ledger (`from_report`), select them in the history
  query; the chart uses the latest non-null bar of the metric in the period. Live judge faithfulness gets its alarm bar
  (`live-quality`, < 0.8 in `infra/observability.tf`) from a constant beside `MEASURES`.
- **Rationale**: the report is the only place bars live (inline in each eval section); old records have no bar, and bars
  change rarely, so the latest one is the right line for the whole period.
- **Alternatives**: a second bar catalogue in the QA app (drifts from the evals); reading bars from the latest QA report
  in S3 (extra calls, misses offline evals); backfilling the ledger (it is append-only by design).

## R2 Y-axis domain
- **Decision**: domain from min/max of points and bar; a nice step (1, 2, 2.5, 5 × 10^k) of about a third of the span;
  floor/ceil to the step; clamp to 0..1 when every value is in 0..1; all values equal → include 0 (nothing to zoom into).
  Zoomed = the domain excludes 0. Indicator: a two-stroke break mark at the foot of the y-axis and the text "zoomed a–b"
  under the title (also in the SVG's accessible name).
- **Rationale**: dataviz guidance allows a non-zero baseline for dots/lines (not bars) when marked; including the bar
  keeps the scale honest.
- **Alternatives**: a "from zero" toggle (not asked); fixed 0..1 (today: hides differences).

## R3 X spacing
- **Decision**: eval charts place each distinct run time in its own evenly spaced column (time order), with the first and
  last run's time under the axis and the run count under the title. Production stays on a daily time axis.
- **Rationale**: runs, not hours, are the unit of comparison; 16 runs on one afternoon in a 30-day period otherwise share
  one pixel column. Daily production is already regular, and its gaps mean "no data that day".

## R4 Source encoding
- **Decision**: `source` → `live` Production (diamond), `ci` Main after deploy (square), `qa` Manual QA run (circle),
  anything else Other (triangle). One toggle row with the shape glyphs is both legend and filter; the chart lists its
  sources; tooltips and the table name them.
- **Rationale**: colour is taken by model; shape is the free channel, and three shapes stay distinct at 8–10 px.

## R5 Model colours
- **Decision**: at most three coloured models (palette slots 1–3, the set that validates all-pairs for dot charts). The
  first three present models in allowed-model order start highlighted; a model keeps its slot while highlighted; picking
  a fourth replaces the earliest pick and takes its slot. Others: small grey context dots, no line.
- **Alternatives**: grey squares for models 4+ (today, ambiguous and clashes with source shapes); eight slots (fail the
  all-pairs CVD floors).

## R6 Grid
- **Decision**: `grid-template-columns: repeat(auto-fill, minmax(18rem, 1fr))`.
