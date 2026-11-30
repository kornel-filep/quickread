# Feature Specification: History chart clarity

**Feature Branch**: `claude/project-thread-bdmuvx` | **Created**: 2026-11-30 | **Status**: Draft

**Input**: Kornel (via the project chat): the history charts of the QA dashboard (quickread-qa.kfilep.me,
specs/016-qa-dashboard, time ranges in specs/020-history-time-ranges) hide the differences. "topic chats exact" sits on a
fixed 0 to 1 axis, so every point clusters at the top right, and the series styles are mixed (grey squares, blue filled
and hollow dots, orange). He wants (1) charts that show the differences: a tighter y-axis with a clear sign that it is
zoomed, the target or threshold line, clearer series and better x spacing; (2) a responsive grid with as many charts per
row as fit, from one up, instead of a fixed two; (3) for every chart and point, a clear way to tell its source: a live
production check (live judge, OTel-derived checks), a run on main, or a manual run from the QA run tool, by legend,
shapes or colours plus a filter. Used in a talk demo.

**Today** (30 Nov 2026 data): live golden evals are all manual QA runs (source `qa`, 5 models, 16 runs of "topic chats
exact" between 0.68 and 1.0, all on 30 Nov); offline golden evals are all main runs after a deploy (source `ci`);
production measures are daily (source `live`). The y-axis always spans 0 to 1 at least. The x-axis is proportional to
time, so a 30-day period puts a day of runs into one pixel column. Models after the third share one grey square marker.
The ledger keeps each metric's score and passed flag, but not its bar.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - See the differences between runs (Priority: P1)

Kornel opens History and each chart's y-axis is fitted to its points and the metric's bar, with nicely rounded ticks.
When the axis does not start at zero, the chart says so (a break mark on the axis and the word "zoomed" with the shown
range). The bar is drawn as a dashed line labelled with its comparison (for example "bar ≥ 0.95"). Runs are spaced evenly
from left to right in time order, so ten runs in one afternoon spread across the chart.

**Why this priority**: it is the main ask: on stage, the audience must see that Nova Lite scored 0.68 once while Sonnet
held 1.0.

**Independent Test**: "topic chats exact" with values 0.68 to 1.0 shows an axis of about 0.6 to 1.0, marked zoomed, the
lowest point near the bottom and each run in its own column.

**Acceptance Scenarios**:

1. **Given** a metric whose values and bar lie between 0.68 and 1.0, **When** the chart renders, **Then** the y-axis
   spans a rounded range that contains them (not 0 to 1), and a zoomed indicator names the range.
2. **Given** a metric whose range includes zero, **When** the chart renders, **Then** no zoomed indicator is shown.
3. **Given** a metric with a known bar, **When** the chart renders, **Then** a dashed line at the bar is labelled with
   the comparison and value, and points that missed it stay hollow.
4. **Given** 16 eval runs on one day inside a 30-day period, **When** the chart renders, **Then** the runs sit in 16
   evenly spaced columns in time order, and the axis labels give the first and last run's time.
5. **Given** all values equal (for example every run 1.0), **When** the chart renders, **Then** the axis still has a
   visible span around the value and the points sit inside it.

---

### User Story 2 - Tell each point's source (Priority: P1)

Every point's marker shape says where it came from: a diamond for production (the live judge, owner feedback, agent
checks of the daily run), a square for main (evals CI runs after each deploy of main), a circle for manual (a run started
from the QA run tool). One legend above the charts explains the shapes, each chart names its sources under its title,
the tooltip names the source in words, and a row of source toggles hides or shows each source everywhere.

**Why this priority**: the talk explains three feedback loops (production, CI, experiments); the audience must see which
loop each point belongs to.

**Independent Test**: turn Manual off; the live golden eval charts disappear (all their points are manual) and
production and offline charts stay.

**Acceptance Scenarios**:

1. **Given** a point from a manual run, **When** hovered or focused, **Then** it is a circle and its tooltip says "Manual
   (QA run tool)".
2. **Given** the source toggles, **When** Kornel turns one off, **Then** its points leave every chart, charts left with no
   points are hidden, and the toggle shows it is off (not by colour alone).
3. **Given** a record with no or an unknown source, **When** shown, **Then** it is labelled "Other source" and still
   shown.

---

### User Story 3 - Clear model series (Priority: P2)

Live eval charts colour at most three models at a time. The model legend is a row of toggles; the first three models
(in the allowed-model order) are highlighted by default. Others are drawn as small grey context points without a line.
Highlighting a fourth model replaces the one highlighted longest ago, and a model keeps its colour while highlighted.

**Why this priority**: five models with three grey squares are unreadable; the dataviz palette validates three colours
for dot charts.

**Independent Test**: highlight Claude Sonnet; it takes the colour of the model it replaced, the other two keep theirs.

**Acceptance Scenarios**:

1. **Given** five models, **When** the page opens, **Then** three are coloured with lines and two are grey context dots.
2. **Given** three highlighted models, **When** Kornel highlights a fourth, **Then** the earliest highlighted one becomes
   grey and the new one takes its colour; the other two keep theirs.
3. **Given** a highlighted model, **When** Kornel toggles it off, **Then** it turns grey and the others keep their colours.

---

### User Story 4 - As many charts per row as fit (Priority: P2)

Charts fill the width: one per row on a phone, two on a small laptop, three or more on a wide or projector screen.

**Independent Test**: at 375 px wide one chart per row; at 1600 px at least four.

### Edge Cases

- Old ledger records have no bar: the chart uses the latest known bar for that metric in the shown period; with none, no
  line is drawn.
- "(info)" metrics carry a bar of 0 that is not a target: no line.
- Counts, cost and kappa outside 0 to 1: the fitted axis works the same way, without clamping to 0 to 1.
- A single run: one centred column.
- Every source toggled off: the page says nothing is shown and how to turn sources back on.
- Production measures stay per day on a time axis (days are already evenly spaced; a missing day stays visible as a gap).

## Requirements *(mandatory)*

- **FR-001**: Each chart's y-axis is fitted to its shown points and its bar with rounded ticks; values limited to 0 to 1
  never get an axis beyond 0 to 1.
- **FR-002**: A chart whose y-axis excludes zero shows a zoomed indicator: a break mark on the axis and a text naming the
  shown range, readable by screen readers.
- **FR-003**: The bar (comparison and value) is kept in the quality ledger for every eval metric from now on, returned by
  the history API, and drawn as a labelled dashed line; production "Live judge faithfulness" uses its alarm bar of 0.8.
- **FR-004**: Eval charts space runs evenly in time order; production charts keep a daily time axis.
- **FR-005**: Each point's source is shown by marker shape (production diamond, main square, manual circle, other
  triangle), named under the chart title, in the tooltip and the table, and explained in one legend.
- **FR-006**: Source toggles show or hide each source on every chart; the state is marked with `aria-pressed` and a
  check or cross, not colour alone.
- **FR-007**: At most three models are coloured; model toggles pick them, a new pick replaces the oldest, and a
  highlighted model never changes colour while highlighted.
- **FR-008**: The chart grid fits as many charts per row as there is room for (about 18 rem each), at least one.
- **FR-009**: The table view stays and gains the bar column; tooltips and focus keep working by keyboard.

## Success Criteria *(mandatory)*

- **SC-001**: On "topic chats exact" (30 Nov data), the lowest and highest runs are at least half the chart height apart
  (today under a third).
- **SC-002**: A viewer names the source of any point in one look (shape plus legend) or one hover (tooltip).
- **SC-003**: At 1600 px wide, at least four charts sit in a row; at 375 px, one.
- **SC-004**: Colours stay distinguishable for colour-blind viewers: at most three coloured series per chart, from the
  validated palette slots.

## Assumptions

- "A scheduled run on main" in the request is the evals CI runs after every deploy of main (`check.yml` on push to
  main); there is no cron-scheduled eval today. The label says "Main (after deploy)".
- "Live production eval from OTel or the live judge" is the existing production section (live judge, judge agreement,
  owner approval, digest and podcast first-try pass), all source `live`.
- Pull-request gate records (suite `golden_pr`) stay out of History, as today.
- The fitted axis is the only y-axis mode; a "from zero" toggle was not asked for.
- Source and model toggles are not kept across reloads.
- Past bars are not backfilled; the next main deploy and the next QA run write them.
