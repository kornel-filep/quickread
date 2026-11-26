# Feature Specification: Continuous evaluation of live digests

**Feature Branch**: `claude/project-thread-04q4ay`

**Created**: 2026-11-26

**Status**: Draft

**Input**: Kornel picked feature 4 from the coordinator's list: "Continuous evaluation of live traffic. Score a
sample of each day's real runs with an LLM judge, alarm when quality drops, and add a CloudWatch Synthetics canary
plus SLOs." It is Story 5 of `specs/006-observability-evals` ("left for the next PR"), and the work is an AWS Meetup
showcase of AWS plus AI quality engineering: "how do you know the agent is still good in production?"

## User Scenarios & Testing *(mandatory)*

### User Story 1 - The real digest is scored every day (Priority: P1)

Every morning, after the digest email goes out, a judge model reads a sample of that day's summaries next to the
articles they came from and decides, for each one, whether everything it says is supported by the article. A
cheap deterministic check also flags numbers in a summary that the article never mentions. The day's scores land
on the QuickRead dashboard next to the golden-set scores, so Kornel can see on one chart whether real traffic
behaves like the test set. When live faithfulness drops below its bar, Kornel gets an email.

**Why this priority**: the golden set only proves the agent works on the cases someone thought of; real feeds
change daily. This is the core of the ask and the centrepiece of the demo.

**Independent Test**: offline, a test runs the scorer against a stored digest with a fake judge and checks the
sample size, the scores, the metric line and the skipped cases. Live, after a deploy, invoking the scorer for a day
that has a digest prints the verdicts and the metrics appear in CloudWatch.

**Acceptance Scenarios**:

1. **Given** today's digest was sent with 8 items, **When** the daily scoring runs, **Then** 5 items picked at
   random are judged, and the day gets a faithfulness score, a numbers-in-source score and a judged count.
2. **Given** a summary states something its article does not say, **When** it is judged, **Then** it counts as
   unsupported and the log names the item and the judge's reason.
3. **Given** the day's faithfulness score is below 0.8, **When** the alarm evaluates, **Then** Kornel gets an
   email that names live digest quality.
4. **Given** today's digest is the keyword fallback, there is no digest, or it has no items, **When** the scoring
   runs, **Then** nothing is judged, no score is published, and the reason is logged.
5. **Given** the judge model fails, **When** the scoring runs, **Then** the run fails visibly (error alarm email)
   and no score is published for that day; the digest email is not affected.
6. **Given** Kornel wants to rescore an earlier day, **When** he invokes the scorer with that day, **Then** that
   day's digest is scored the same way.

---

### User Story 2 - The web view is checked every hour (Priority: P2)

A synthetic user opens the QuickRead web page every hour, signs in with the real password and loads the digest
list. If it fails twice in a row, Kornel gets an email. Each run's result and timing are kept, so the sign-in
journey has a visible history.

**Why this priority**: the web view is used rarely, so an outage could go unnoticed for days; a canary also gives
the availability SLO real traffic to measure.

**Independent Test**: offline, the canary script is tested against a fake web server (page, sign-in, digest list,
and a wrong-password failure). Live, the canary's runs appear in CloudWatch Synthetics after a deploy.

**Acceptance Scenarios**:

1. **Given** the web view works, **When** the canary runs, **Then** the run passes and its duration is recorded.
2. **Given** sign-in or the digest list fails, **When** the canary runs, **Then** the run fails with the step and
   status that failed.
3. **Given** two consecutive failed hours, **When** the alarm evaluates, **Then** Kornel gets an email.
4. **Given** any run, **When** its logs and artifacts are read, **Then** they never contain the password or the
   session cookie.

---

### User Story 3 - Service level objectives (Priority: P2)

CloudWatch Application Signals shows three objectives with their error budgets: the web view answers without
errors, the hourly sign-in journey succeeds within 10 seconds, and the live summaries stay faithful. "Is QuickRead good?"
becomes three numbers with a budget, including one for AI quality.

**Why this priority**: SLOs turn the signals from Stories 1 and 2 into a target with a budget; they need those
signals first.

**Independent Test**: offline, the infrastructure plan contains the three objectives with their goals. Live, they
appear in Application Signals and show attainment after a day of data.

**Acceptance Scenarios**:

1. **Given** the stack is deployed, **When** Kornel opens Application Signals SLOs, **Then** he sees web
   availability, sign-in journey and digest faithfulness with their goals and remaining budget.
2. **Given** the canary fails for an hour, **When** the sign-in objective is read, **Then** its budget has gone
   down.

### Edge Cases

- **The article cannot be fetched again** (dead link, paywall): the judge still gets the title and the feed excerpt
  the agent saw, so an item is never judged against nothing.
- **The agent read the full article** but the judge only had the excerpt: the judge reads the article again, so
  facts from the full text count as supported.
- **Summaries carry injected instructions from a feed**: the judge prompt treats source text as data and counts a
  summary that obeys them as unsupported (same prompt as the golden evals).
- **Old digests stored before this feature** have no excerpt: they are judged against the title and the article
  fetched again.
- **No data on a day** (fallback, no digest, judge failed): the quality alarm does not fire on missing data; the
  existing fallback alarm and the scorer's error alarm cover those cases.
- **Canary secret handling**: the canary reads the password from the managed secret store at run time; it is never
  in the canary's configuration, logs, screenshots or reports.
- **Cost**: one judge call a day and 24 canary runs a day; no per-request cost grows with traffic.
- **Telemetry must not fail a run**: the scorer runs separately after the digest, so a judge or scoring failure can
  never stop or change the email.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Once a day, after the digest run, the system MUST score a random sample of up to 5 items of that
  day's digest, unless the digest is missing, empty or the keyword fallback (then it logs why and publishes
  nothing).
- **FR-002**: Each sampled item MUST be judged by a judge model different from the digest model, using the same
  judge instructions as the live golden evals, against the item's title, the feed excerpt the agent received and,
  when it can be fetched, the article text (same size limit as the agent's reader).
- **FR-003**: Each sampled item MUST also get the deterministic check for numbers that appear in the summary but
  not in its source.
- **FR-004**: The run MUST publish, as CloudWatch metrics, the day's faithfulness (share of judged items fully
  supported), numbers-in-source (share without unsupported numbers) and judged count, and MUST log every
  unsupported item with its URL and the judge's reason (no secrets, no full article text).
- **FR-005**: The stored digest MUST keep each item's feed excerpt so the scorer can judge against what the agent
  saw.
- **FR-006**: An alarm MUST email the owner when the day's faithfulness is below 0.8; a scorer error MUST also
  email the owner; missing data MUST NOT alarm.
- **FR-007**: The scorer MUST accept an explicit day to rescore an earlier digest.
- **FR-008**: A synthetic check MUST run every hour: load the web page, sign in with the password read from the
  managed secret store at run time, and load the digest list, all within 10 seconds; any failed or slow step fails
  the run with the step and status.
- **FR-009**: An alarm MUST email the owner when the synthetic check fails in two consecutive hours.
- **FR-010**: The synthetic check's artifacts MUST be stored with bounded retention and MUST NOT contain the
  password or session cookie.
- **FR-011**: Three service level objectives MUST exist, each counting events over a rolling 30 days: web
  availability (web requests without error, goal 99%), sign-in journey (synthetic runs that pass, goal 95%), and
  digest faithfulness (judged live summaries that are supported, goal 90%).
- **FR-012**: The dashboard MUST show live quality next to the golden-set scores, and the synthetic check's
  success and duration.
- **FR-013**: All new resources MUST be defined in OpenTofu, with least-privilege permissions and retention on
  every new log or artifact store; the deploy identity gains only the permissions the new resources need.
- **FR-014**: The added monthly AWS cost MUST stay under 3 USD at current volume.

### Key Entities

- **Live verdict**: day, item URL, supported (yes/no), judge's reason, numbers missing from the source.
- **Live quality score**: day, faithfulness, numbers-in-source, judged count; a metric per day.
- **Synthetic run**: time, passed/failed, failed step and status, duration.
- **Service level objective**: name, indicator, goal, rolling window, remaining budget.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Every day with a sent, non-fallback digest has a live quality score within 3 hours of the email.
- **SC-002**: A day whose sampled summaries are less than 80% supported produces an alert email within one hour of
  the score being published.
- **SC-003**: A web view outage of two hours or more produces an alert email within three hours of its start.
- **SC-004**: Live and golden faithfulness are on the same dashboard chart, so the owner compares them in one look.
- **SC-005**: Three objectives with error budgets are visible in the console, one of them about AI quality.
- **SC-006**: The added monthly cost stays under 3 USD (checked in Cost Explorer a month after the deploy).

## Assumptions

- **Scope**: AgentCore online evaluations and Bedrock Evaluations jobs from 006 Story 5 are left out. 006
  research R9 could not confirm that QuickRead's hand-written spans fit AgentCore Evaluations, and Kornel asked for
  an LLM judge on real runs, canary and SLOs. They stay a possible later spike.
- **Sample size 5**: enough to catch a bad day (2 unsupported out of 5 trips the 0.8 bar) at about one cent a day.
- **Judge**: Amazon Nova Pro on Bedrock, as in the golden evals (006 R10), so live and golden faithfulness are
  measured by the same judge and instructions.
- **Schedule**: the scorer runs two hours after the daily run (09:00 Europe/Budapest by default), long enough for
  a 15-minute run to finish.
- **Bar 0.8 for live faithfulness** (golden bar is 0.95): a 5-item sample is noisy, and one unsupported item must
  not page the owner.
- **Synthetic check is API-level** (page load, sign-in, digest list over HTTPS), not a scripted browser: it tests the
  same path the browser uses, needs no browser dependency, and is easy to test offline.
- **SLO windows and goals**: rolling 30 days for all three; web 99%, sign-in 95% (an hourly run hits a cold start,
  so a few slow hours a month are expected), faithfulness 90% of judged summaries (below the 0.95 golden bar, as
  real feeds are messier than the curated set).
- **10-second sign-in limit**: the hourly run nearly always meets a cold web function with the tracing layer, which
  takes a few seconds; 10 seconds still catches a real slowdown.
- **Live verification**: this sandbox has no AWS credentials; infrastructure is checked with `tofu validate` and
  mocked `tofu test`, logic with unit tests. The deploy and live checks run from Kornel's Mac after the merge.
- **Deploy identity**: the new resource types (Synthetics, Application Signals SLOs, the canary's bucket) need new
  deploy-role permissions in `infra/ci`, applied by hand from Kornel's Mac before the merge.
