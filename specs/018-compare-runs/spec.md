# Feature Specification: Compare eval runs side by side

**Feature Branch**: `claude/project-thread-mdkfpr` | **Created**: 2026-11-30 | **Status**: Draft

**Input**: Kornel (via the project chat): select two or more eval runs on the QA dashboard
(quickread-qa.kfilep.me, specs/016-qa-dashboard) and compare them side by side. The same metrics line up across runs in
charts and bars, and the view still works when the runs evaluated different eval sets, different models or different
judges. Also remove the rule "The judge must be a different model from the one it judges" from the run form and from any
server-side validation. QuickRead is the basis for a talk on Quality Engineering, so the comparison should demo well.

**Today**: each run has its own page with a table of metrics. Comparing two runs means opening two tabs and reading
numbers across them. The run form, the QA API and the live eval runner all refuse a run whose judge is the model under
test.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Compare runs metric by metric (Priority: P1)

On the Runs page Kornel ticks two to four runs and presses Compare. A comparison page shows every metric once, with one
bar per run lined up on the same scale, the bar each run had to meet, whether it met it, and how far each run is from
the first (baseline) run.

**Why this priority**: it is the request. "Same evals, another model" is the on-stage experiment, and the comparison is
where the audience sees the answer.

**Independent Test**: with two finished runs that share metrics, select both, press Compare, and check each shared metric
shows two bars on one scale with values, bars and the difference to the baseline.

**Acceptance Scenarios**:

1. **Given** the Runs list, **When** Kornel ticks two runs, **Then** a Compare control shows how many are selected and
   opens the comparison; with fewer than two ticked it is disabled, and a fifth run cannot be ticked.
2. **Given** the comparison of runs A (oldest) and B, **When** it loads, **Then** each metric is one row with one bar per
   run in a fixed run colour and letter, the value printed at the bar end, the bar to meet marked on the bar, a met /
   missed mark that is not colour alone, and B's difference to A.
3. **Given** the comparison page, **When** Kornel copies its address and opens it later, **Then** the same runs are
   compared.
4. **Given** a bar or value, **When** Kornel hovers or focuses it, **Then** a tooltip names the run, its model, the value,
   the bar and the difference to the baseline.

---

### User Story 2 - See what differs between the runs (Priority: P1)

Above the metrics, the comparison lists each run's set-up (status, evals, model, judge, guardrail, commit, when, bars
met) side by side and marks the set-up rows that differ between the runs, then summarises per run which metrics newly
missed or newly met their bar compared with the baseline.

**Why this priority**: a fair comparison changes one thing at a time; showing what changed is the Quality Engineering
point of the talk, and the regression summary is the headline the audience reads first.

**Independent Test**: compare a Nova run with a Claude run on the same commit and judge; only the Model row is marked as
differing, and a metric that passed in A and failed in B is listed as newly missed for B.

**Acceptance Scenarios**:

1. **Given** runs that differ only in model, **When** the comparison loads, **Then** the Model row is marked as differing
   and the others are not.
2. **Given** a metric that met its bar in the baseline and missed it in B, **When** the comparison loads, **Then** B's
   summary lists it as newly missed; the reverse is listed as newly met.

---

### User Story 3 - Compare runs that are not alike (Priority: P2)

Runs may have evaluated different eval suites, used different models or judges, or a judge that is also the model under
test. The comparison still works and says what makes a gap hard to read.

**Why this priority**: real experiments change the set-up; the view must not break or mislead when they do.

**Independent Test**: compare a ranking-only run with an all-suites run; ranking metrics show both bars, the others show
the bar for the run that has them and "not run" for the other, and a filter narrows the list to shared metrics.

**Acceptance Scenarios**:

1. **Given** runs with different eval sets, **When** the comparison loads, **Then** every metric any run produced is
   listed, a run without it shows "not run" in its place, a note says the eval sets differ, and the regression summary
   counts only metrics both runs have.
2. **Given** runs with different judges, **When** the comparison loads, **Then** a note says that judge-scored metrics
   were scored by different judges.
3. **Given** a run whose judge is the model under test, **When** the comparison loads, **Then** a note says that run
   graded itself.
4. **Given** the filter, **When** Kornel picks "shared by every run" or "met / missed differs", **Then** only those metrics
   are listed.

---

### User Story 4 - A judge may be the model under test (Priority: P2)

Kornel can start a run whose judge is the same model as the model under test, from the form and through the API, and
the live eval runner accepts it.

**Why this priority**: it is asked for, and it makes "how much does self-grading inflate scores?" an experiment the
comparison can show.

**Independent Test**: choose the same model for both in the run form; Start run is enabled and the run starts.

**Acceptance Scenarios**:

1. **Given** the same model as model under test and judge, **When** Kornel starts the run, **Then** it is accepted and
   runs; no message says the judge must differ.

### Edge Cases

- A selected run is still running, wrote no results or failed to load: its column says so and the other runs still
  compare.
- An address with an unknown run, fewer than two runs, more than four, or a malformed id: the page says what is wrong and
  links back to the Runs list.
- Metrics on very different scales (scores 0..1, counts, cost, tokens): each metric row has its own scale shared by its
  bars, so runs line up within a metric and no metric squashes another.
- Informational metrics (no bar to meet): bars and values only, no met / missed mark.
- A metric whose bar changed between runs (an older commit): each run's bar is marked on its own bar.
- A value of zero: no bar is drawn, the value "0" is still printed.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The Runs list lets Kornel select two to four runs and open a comparison of them.
- **FR-002**: The comparison has its own address that names the runs, so it can be reopened and shared with the signed-in
  owner.
- **FR-003**: Runs are lettered A, B, C, D from oldest to newest and keep one colour each across the page; A is the
  baseline.
- **FR-004**: The comparison shows each run's set-up side by side and marks the set-up attributes that differ.
- **FR-005**: For each run after A, the comparison lists the metrics shared with A that newly missed or newly met their
  bar.
- **FR-006**: Every metric any selected run produced is one row; each run has a bar on the row's shared scale, the value
  at its end, its bar to meet, a met / missed mark that is not colour alone, and the difference to A; a run without the
  metric shows "not run".
- **FR-007**: A filter above the metrics shows all metrics, only metrics shared by every run, or only metrics whose met /
  missed result differs between runs.
- **FR-008**: Notes explain differing eval sets, differing judges, and runs whose judge is the model under test.
- **FR-009**: Hover and keyboard focus on a bar show its run, model, value, bar and difference to A; the same values are
  readable without hovering.
- **FR-010**: Colours meet the dashboard's chart palette rules in light and dark themes and identity never rests on
  colour alone.
- **FR-011**: The run form, the QA API and the live eval runner accept a judge that is the model under test.
- **FR-012**: The comparison reads runs the dashboard can already read; it starts nothing and changes nothing.

### Key Entities

- **Run** (specs/016 data-model.md): set-up plus its live and offline reports.
- **Metric row**: a metric name, and per run either nothing ("not run") or value, operator, bar and passed.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: From the Runs list, Kornel opens a comparison of two runs in two clicks plus the ticks.
- **SC-002**: For any shared metric, a viewer can tell which run scored higher and whether each met its bar in under five
  seconds, from a projector, without hovering.
- **SC-003**: Comparing runs with different eval sets, models or judges never shows an error for the runs that loaded,
  and every differing set-up attribute is marked.
- **SC-004**: A run with the same model as model under test and judge can be started and finishes with results.

## Assumptions

- Up to four runs: the dashboard's palette keeps four bar colours distinguishable for colour-blind viewers when each bar
  is also lettered; more runs would need a different form (a table).
- Baseline is the oldest selected run, so differences read as "since A".
- No new API: the comparison loads each run with the existing run endpoint (up to four requests).
- Only runs in the Runs list (the 20 most recent) can be ticked; an older run can still be compared through the address.
- Self-grading is allowed but flagged, not forbidden; the judge allow-list still limits which models may judge.
- No new telemetry: the comparison is a read-only page over existing data (constitution VI).
