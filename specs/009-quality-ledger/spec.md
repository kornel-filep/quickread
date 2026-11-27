# Feature Specification: Quality ledger

**Feature Branch**: `claude/project-thread-i171qc` | **Created**: 2026-11-27 | **Status**: Draft

**Input**: Kornel, after the 2026-11-27 podcast check failed three times and left only a `PodcastFallback = 1` metric:
"If it fails the quality check, I want this failure to historically be available to me in the future so I can derive
the speed of improvement. Think like an AWS architect here." He approved the proposal
(https://claude.ai/artifact/SjgfqvDyLzEd7ebZQEuSif) with its recommended options: S3 + Glue + Athena, the ledger ships
with the podcast fix (`.specify/bugs/podcast-topic-repeat`), charts from the Athena console and saved queries for now.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Every quality check leaves a permanent record (Priority: P1)

Each time a check judges the AI's output, one record is kept for good: which check, which attempt, pass or fail, a
score when there is one, stable failure codes, a short reason, and the version that produced it (commit, model,
prompt hash). Today's podcast failure would have left three records with code `topic_repeat`, not one counter.

**Independent Test**: a daily run with a fake runtime whose podcast fails twice and passes once writes three
`podcast_check` records (attempts 1-3, the first two with their codes) and one `run` record with the run's metrics.

**Acceptance Scenarios**:

1. **Given** the podcast or digest agent submits, **When** a submit is checked, **Then** one record per attempt is kept
   with its codes and reason, and the agent's last state (passed, failed, never submitted) is visible.
2. **Given** the daily run ends (sent, fallback or crashed), **When** it finishes, **Then** one `run` record holds the
   same numbers as the run's metric line (collected, fallbacks, guardrail blocked/ungrounded, audio and podcast
   fallbacks) and whether it succeeded.
3. **Given** the daily judge scores the sample, **When** it finishes, **Then** one record per judged summary
   (supported, numbers in source, the judge's short reason) and one daily record with the day's scores are kept.
4. **Given** the owner rates a story, **When** the rating is saved, **Then** a `feedback` record is kept too.
5. **Given** a merge to main deploys, **When** the offline evals and (if enabled) the live golden evals run, **Then**
   each metric and each failing case is kept with the commit it ran on.

### User Story 2 - The owner can chart improvement and attribute it (Priority: P1)

The owner opens the Athena console and runs saved queries: first-try pass rate per check per week, attempts to pass
and fallback rate, failure mix by code, and scores grouped by commit or prompt hash.

**Independent Test**: after deploy, the saved queries run in the workgroup and return rows from the backfilled and the
new records.

### User Story 3 - History from before the ledger is not lost (Priority: P2)

A one-off backfill imports what still exists: the QuickRead CloudWatch metric history (daily run, live judge, golden
live), the last 30 days of podcast and digest check failures from the daily run's logs (including 2026-11-27), and
the stored ratings. Running it twice does not duplicate records.

**Independent Test**: the backfill against fake CloudWatch, Logs and DynamoDB writes the expected records under fixed
keys; a second run overwrites them.

### Edge Cases

- Storage unavailable or not configured (local runs, tests, before the first deploy): the run, judge, rating and CI
  job carry on; a warning is logged, nothing is retried.
- A check's error text changes wording: unknown messages get code `other`, so new failures are still counted.
- An agent never submits, or the runtime call fails: one record with attempt 0 and the error's code.
- Records never hold article text, prompts, model replies, cookies or the password; reasons are capped at 300
  characters.
- Re-run of a day (manual invoke): its records are added, not merged; queries count by run time.

## Requirements *(mandatory)*

- **FR-001**: One record per check result with: record schema version, time, day, suite, subject, attempt, passed,
  score, codes, reason (≤ 300 characters), metrics (name → number), commit, model, prompt hash, judge model, trace id,
  source (`live`, `ci`, `backfill`). Suites: `podcast_check`, `digest_check`, `run`, `live_judge`, `feedback`,
  `golden_offline`, `golden_live`.
- **FR-002**: Records are kept indefinitely in private, versioned storage and are queryable with SQL by suite and day
  without loading other data.
- **FR-003**: Writing a record can never fail or slow down a run by more than one write call per suite per run.
- **FR-004**: Failure codes come from one mapping of check messages to stable codes (`topic_repeat`,
  `numbers_missing`, `ungrounded`, `unknown_story`, `duplicate`, `length`, `link`, `non_interest`, `shape`,
  `unsupported`, `no_submit`, `error`, `other`).
- **FR-005**: The daily run records podcast and digest attempts and the run outcome; the judge records its verdicts;
  the web view records ratings; CI records offline evals on every deploy and live golden evals when they run.
- **FR-006**: Saved queries for the four trend questions of User Story 2 exist in the query workgroup.
- **FR-007**: A backfill command imports the existing metric history, 30 days of check failures from logs and the
  stored ratings, idempotently.
- **FR-008**: Alarms and dashboards stay on CloudWatch; nothing existing is removed.

### Key Entities

- **Quality record**: one check result as in FR-001. Many per run; never updated after writing.

## Success Criteria *(mandatory)*

- **SC-001**: After the first daily run on the new version, the podcast's attempts, the digest's attempts, the run
  outcome and (two hours later) the judge's verdicts are all queryable, each tagged with the deployed commit.
- **SC-002**: The 2026-11-27 podcast failure is queryable with code `topic_repeat` after the backfill.
- **SC-003**: The first-try pass rate per week query answers in under a minute and scans under 10 MB.
- **SC-004**: Storage and query cost stays under $1 a month.

## Assumptions

- Volume: ~40 records a day plus ~30 per deploy; years of history stay in megabytes.
- The owner reads trends in the Athena console; a chart page in the web view or QuickSight is out of scope.
- Per-article guardrail detail is out of scope: the run record carries the blocked and ungrounded counts.
- PR runs (no AWS credentials) are not recorded; offline evals are recorded for every commit that deploys.
- Older history than CloudWatch's 15 months or the logs' 30 days does not exist and is not reconstructed.
