# Feature Specification: QuickRead QA dashboard

**Feature Branch**: `claude/project-thread-aivl4w` | **Created**: 2026-11-27 | **Status**: Draft

**Input**: Kornel: "Lets add a quality dashboard, however it should not be a part of the quickreads app. Could we make
its as a separate app which is deployed to the same domain? Something like quickread-qa.kfilep.me. This could be an app
on its own, which would be able to trigger test executions for the quickread app, visualize them, we would even be able
to configure the model for specific evals, pick specific evals, etc."

**Today**: every quality result already lands in the quality ledger (specs/010-quality-ledger), but the only ways to see
it are the Athena console and the CloudWatch dashboard. Live golden evals run only from a laptop with AWS credentials or
in the opt-in CI job after a deploy, always with the production model and every eval at once.

**Why now**: QuickRead is the basis for a talk on quality engineering on AWS. The story needs one place that shows
quality improving over time and lets the speaker run an experiment ("same evals, another model") on stage.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - See quality over time (Priority: P1)

Kornel opens quickread-qa.kfilep.me, signs in, and sees how QuickRead's quality has moved: each golden eval score
(offline and live) over time, marked by the commit and model that produced it, and production quality per day (live
judge faithfulness, human-vs-judge agreement, owner approval of stories, first-try pass rate of the digest and the
podcast).

**Why this priority**: making improvement over time visible is the point of the dashboard and of the talk; it needs no
new runs to be useful, because the ledger already holds history.

**Independent Test**: with ledger records from CI and production present, the history page shows one chart per eval
metric and one per production measure, each point showing its day, value, commit, model and whether it passed.

**Acceptance Scenarios**:

1. **Given** golden eval records in the ledger, **When** Kornel opens the history page, **Then** each metric is a chart
   over time, points from different models are told apart, and a point shows commit, model, judge and source on hover
   or focus.
2. **Given** production records, **When** the page loads, **Then** daily production measures are charted beside the
   evals.
3. **Given** a measure that a newer QuickRead version adds to the ledger (a new eval metric or a new suite such as
   judge agreement or the red-team suite), **When** its records exist, **Then** it appears without a dashboard change
   (eval metrics) or with a one-line mapping (production suites).
4. **Given** no records for the chosen period, **When** the page loads, **Then** it says so instead of drawing empty
   charts.

---

### User Story 2 - Start an eval run with chosen evals and models (Priority: P1)

Kornel picks which eval suites to run (any subset of the live golden suites, plus the offline evals), the model under
test and the judge model from a fixed list, and whether the Bedrock guardrail is on, then starts the run. The run tests
the QuickRead commit that is deployed now.

**Why this priority**: it is the "trigger test executions" and "configure the model for specific evals" part of the
request, and the on-stage experiment.

**Independent Test**: start a run with only the ranking suite and a non-default model; the run appears as in progress,
finishes, and its scores are in the ledger tagged with that model and source `qa`.

**Acceptance Scenarios**:

1. **Given** the run form, **When** Kornel picks suites, a model, a judge and the guardrail setting and starts it,
   **Then** a run starts and appears at the top of the run list as queued or in progress.
2. **Given** a run is already queued or in progress, **When** Kornel tries to start another, **Then** it is refused
   with a message saying a run is in progress (one run at a time).
3. **Given** the same model chosen as model under test and as judge, **When** Kornel starts the run, **Then** it is
   refused: the judge must differ from the model it judges.
4. **Given** a suite, model or judge outside the allowed lists (for example a hand-made request), **When** it is sent,
   **Then** it is refused and no run starts.
5. **Given** no suite picked, **When** Kornel tries to start, **Then** the start is refused.

---

### User Story 3 - Follow runs and read their results (Priority: P2)

Kornel sees the recent runs with their status (queued, in progress, passed, failed, errored), settings and duration.
Opening a run shows each score against its bar, the failed golden cases with the reason, and a link to the run's log.

**Why this priority**: a started run is only useful once its result can be read; the history page (US1) already
shows the scores over time, so this is the detailed view.

**Independent Test**: open a finished run; every metric shows value, bar and pass/fail; failed cases are listed; an
in-progress run shows its status and updates when reloaded.

**Acceptance Scenarios**:

1. **Given** finished runs, **When** Kornel opens the run list, **Then** the newest runs show status, suites, model,
   judge, guardrail, commit, start time and duration.
2. **Given** a finished run, **When** Kornel opens it, **Then** each metric shows its value, its bar and pass or fail,
   and each failed case shows its id and reason.
3. **Given** a run that crashed before writing results, **When** Kornel opens it, **Then** it shows that no results
   were written and links to the run's log.
4. **Given** a run in progress, **When** its page is open, **Then** the status refreshes on its own until it finishes.

### Edge Cases

- Wrong password or expired session: the app asks to sign in again; no data or run start without a valid session.
- The ledger query is slow or fails: the history page shows an error and a retry, the runs pages still work.
- A run's model is not available in the account (no access granted in Bedrock): the run fails, and its log says why.
- The deployed commit changes while a run is in progress: the run keeps testing the commit it started with.
- Partial runs (a subset of suites) are charted like full runs; a metric missing from a run leaves no point.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The dashboard MUST be a separate app at its own address under the owner's domain (quickread-qa.kfilep.me),
  deployed and protected separately from the QuickRead web view: its own password and sessions, its own permissions.
- **FR-002**: Every page and data request except sign-in MUST require a signed-in session; the app follows the web
  view's protections (signed, expiring, HTTP-only cookie; JSON-only writes; strict content security policy).
- **FR-003**: The history page MUST chart each golden eval metric (offline and live) over a chosen period (default 90
  days), one point per eval run, distinguishing models and showing commit, model, judge, source and pass/fail per point.
- **FR-004**: The history page MUST chart daily production measures: live judge faithfulness, human-vs-judge agreement,
  owner approval rate, and first-try pass rate of digest and podcast.
- **FR-005**: The owner MUST be able to start a run choosing: one or more suites (live: topic chats, ranking,
  summaries, podcasts, dedup, recall, guardrail; plus offline evals), the model under test and the judge from allowed
  lists, and guardrail on or off.
- **FR-006**: The app MUST refuse a run whose suites, model or judge are not in the allowed lists, whose judge equals
  its model, which has no suite, or which would start while another run is queued or in progress.
- **FR-007**: A run MUST test the deployed QuickRead commit and write its results to the quality ledger, tagged with
  commit, model, judge and source `qa`, so runs appear on the history page.
- **FR-008**: The run list MUST show the recent runs (at least the last 20) with status, settings, commit, start time
  and duration; a run page MUST show each metric against its bar, the failed cases, and a link to the run's log.
- **FR-009**: The allowed model lists MUST be configuration in the repository, so adding a model (for example Claude
  once QuickRead supports it) needs no code change in the dashboard.
- **FR-010**: Runs MUST NOT touch production data (topics, digests, ratings) or send email; they only call models and
  write eval results.
- **FR-011**: The app MUST NOT put the password, cookies or keys in logs, traces or run settings.

### Key Entities

- **Run**: one on-demand eval execution: id, status, suites, model, judge, guardrail on/off, commit, start and end
  time, link to its log, and its reports (live and/or offline scores and failures).
- **Eval point**: one golden metric value from the ledger: metric name, offline/live, value, passed, time, commit,
  model, judge, source (`ci` or `qa`).
- **Production point**: one day of a production measure: measure, day, value, number of records behind it.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: From sign-in, the history of every eval metric and production measure is visible in under 10 seconds.
- **SC-002**: Starting a run with chosen suites and models takes under 30 seconds of the owner's time and no terminal,
  credentials or console.
- **SC-003**: 100% of finished runs that wrote results appear on the history page with their model and commit.
- **SC-004**: 0 runs start with a suite, model or judge outside the allowed lists, with judge equal to model, or while
  another run is in progress (verified by tests).
- **SC-005**: The dashboard adds no noticeable idle cost: with no runs, it costs well under 1 USD a month.

## Assumptions

- "Configure the model for specific evals" is read as: each run picks its suites and its model and judge. Saved per-suite
  model defaults are not built; running two runs with different models gives the comparison.
- Runs test the commit deployed on main (what the QA app's own deploy shipped), not pull request branches.
- The allowed models are the Nova models QuickRead already uses plus Claude (claude-sonnet-5-5, claude-haiku-5-5,
  claude-opus-5-5) through the optional Anthropic provider (parallel work, specs/013-claude-provider): any model id that
  starts with `claude-` goes to the Anthropic API with the key in the secret `quickread/anthropic`. Until that provider
  is merged and the key is set, a run with a Claude model fails and its log says why.
- The dashboard has its own password (generated, stored in the secret store like the web view's).
- Runs are not published to the CloudWatch eval charts (those stay "production model after each deploy"); the ledger
  is their record.
- The production dashboard measures are read from what the ledger already records; judge agreement appears once its
  suite is deployed (parallel work).
