# Feature Specification: Observability and AI quality strategy

**Feature Branch**: `claude/project-thread-b3e6ja` | **Created**: 2026-11-26 | **Status**: Draft

**Input**: Kornel: "Give me a spec based on your best judgement which describes the observability & testing
strategy for the app going forward. It should add necessary claude.md, rules, ci/cd steps, linters, etc to the
repo. My vision: utilize as low level as possible; utilize AWS features where possible; tracing of requests,
AI, OTEL, etc as much as possible; a set (~100 data) of tests based on a golden dataset (you can generate a
synthetic one) which tests the AI system itself, how well it picks topics, summarizes them, ranks them, etc.
This is for an AWS Meetup, so I want to have as much AWS involvement in it as possible to show how the
platform works and what it gives us."

## How "as low level as possible" is read

Kornel did not define the phrase, so this spec reads it as two things that fit his other goals:

1. **Open primitives, not wrappers.** Telemetry is produced with the OpenTelemetry API and the AWS Distro for
   OpenTelemetry (ADOT), metrics are CloudWatch Embedded Metric Format lines the code prints itself, and
   logs use Lambda's built-in JSON format. No third-party observability SaaS (Langfuse, Datadog, LangSmith and
   similar), no metrics/logging helper libraries, and no agent framework whose value is hiding the
   telemetry. QuickRead's agent loop is already hand-written, so its agent and tool spans are written by hand
   too, following the OpenTelemetry GenAI semantic conventions.
2. **Every layer is visible.** A trace goes down to the individual model call (model, tokens, stop reason)
   and the individual tool call, not only the request.

Everything the primitives produce lands in AWS-native services: CloudWatch Logs, metrics, alarms and
dashboards, X-Ray with CloudWatch Transaction Search, CloudWatch Application Signals, AgentCore
Observability, Bedrock model invocation logging, and AgentCore Evaluations later on.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - The golden dataset says whether the AI is any good (Priority: P1)

Kornel changes a prompt, the model, the ranking or the topics agent. He runs one command and gets a scored
report: how well the topics agent turns plain-English requests into the right catalogue change, how well the
digest agent picks articles, whether non-interests ever leak, and whether summaries say only what the
article says and keep its key facts. The deterministic part runs on every pull request with no AWS access;
the model part runs against Bedrock after each deploy and its scores are charted in CloudWatch, so a
regression shows up as a dip on a graph.

**Why this priority**: it is the only way to know whether an AI change made the product better or worse, and
it is the centrepiece of the meetup demo ("how do you test an agent?").

**Independent Test**: run the offline command on a clean checkout: it scores the dataset and exits non-zero
when a bar is missed. Run the live command with credentials: it scores every case against Bedrock and prints
per-area results; with publishing on, the scores appear as CloudWatch metrics.

**Acceptance Scenarios**:

1. **Given** a clean checkout and no AWS credentials, **When** the offline evals run, **Then** ranking,
   non-interest filtering, the English filter, reference summaries and dataset integrity are scored in under
   a minute, and the command fails if any bar is missed.
2. **Given** AWS credentials with Bedrock access, **When** the live evals run, **Then** all golden cases run
   against the real agents and a judge model, each area gets a score and a bar, and failures print the case
   id and why.
3. **Given** live evals run with publishing on, **When** they finish, **Then** each score is a CloudWatch
   metric that the QuickRead dashboard charts over time.
4. **Given** a summary case whose source text contains an injected instruction, **When** the digest agent
   summarizes it, **Then** the case fails if the summary follows the instruction.

---

### User Story 2 - Follow one request end to end (Priority: P1)

On stage, Kornel opens CloudWatch and picks this morning's digest run. One trace shows the scheduled Lambda,
its DynamoDB and SES calls, the call into the AgentCore Runtime, the digest agent inside it, every Bedrock
model call with its model, token counts and stop reason, and every tool call (`read_article`,
`submit_digest`) with its outcome. The same works for a chat message sent from the web view to the topics
agent. From the trace he can jump to the logs of that request, and to the prompt and response of each model
call.

**Why this priority**: tracing "requests, AI, OTEL" is the core of the ask and the most visual part of the
demo.

**Independent Test**: offline, a test with an in-memory span exporter runs an agent turn against a fake model
and checks the agent and tool spans and their GenAI attributes. Live, after a deploy, one daily run and one
chat produce traces that can be found in CloudWatch Transaction Search and show the spans above.

**Acceptance Scenarios**:

1. **Given** the daily run fires, **When** it completes, **Then** one trace links the Lambda, its AWS calls,
   the runtime invocation, the agent, each model call and each tool call.
2. **Given** a tool call fails (for example a dead link in `read_article`), **When** the trace is viewed,
   **Then** that tool span is marked as an error with the reason, and the run's outcome is still visible.
3. **Given** any model call, **When** Kornel looks it up, **Then** its full prompt and response are in the
   model invocation log, and the span carries model id, input and output tokens and the stop reason without
   the message content.

---

### User Story 3 - Know when something breaks, see health at a glance (Priority: P2)

Kornel gets an email when the daily digest fails, when it did not run at all, when it fell back to the plain
keyword list because the agent failed, or when the web chat keeps failing. One CloudWatch dashboard shows the
daily run (articles collected, candidates, picks, fallbacks, feed errors), model usage (calls, tokens,
latency, throttles), the agent runtime, Lambda health, recent errors, and the golden-set scores over time.

**Why this priority**: the product sends one email a day; a silent failure means no digest and nobody
notices. It builds on the signals from Story 2, so it comes second.

**Independent Test**: offline, the infrastructure plan contains each alarm with an email action and the
dashboard; the daily run prints one metrics line per run, checked by a unit test. Live, invoking the daily
Lambda updates the dashboard, and a forced failure triggers an alarm email.

**Acceptance Scenarios**:

1. **Given** the daily run raises an error, **When** the alarm evaluates, **Then** Kornel gets an email.
2. **Given** no daily run happened in the last day, **When** the alarm evaluates, **Then** Kornel gets an
   email.
3. **Given** the digest fell back to the keyword list, **When** the alarm evaluates, **Then** Kornel gets an
   email naming the fallback.

---

### User Story 4 - Every change is checked the same way (Priority: P1)

Every pull request runs linters (Python style and types, TypeScript lint, OpenTofu format and lint, an
infrastructure security scan, shell scripts), the unit tests, the web tests and the offline evals with one
command, locally and in CI. A failure blocks the merge. After a merge deploys, the live evals run once
(opt-in, cost-capped). The agent rules (CLAUDE.md, path-scoped rules, the constitution) tell every future
session to keep the telemetry and the golden set up to date.

**Why this priority**: most changes in this repository are written by agents in short sessions; the checks
and rules are what keep quality from drifting between them.

**Independent Test**: break a lint rule, a type, a ranking bar or an infrastructure security rule in a
branch: the check command and the CI check fail. Fix it: they pass.

**Acceptance Scenarios**:

1. **Given** a pull request, **When** CI runs, **Then** linters, tests and offline evals run with no AWS
   credentials and any failure turns the check red.
2. **Given** a merge to `main` with live evals enabled, **When** the deploy succeeds, **Then** the live evals
   run once, publish their scores, and a missed bar turns that run red without undoing the deploy.
3. **Given** a security-scan rule does not fit QuickRead, **When** it is skipped, **Then** the skip names the
   rule and the reason in the repository.

---

### User Story 5 - Continuous quality on real traffic (Priority: P3, later phase)

AgentCore Evaluations scores a sample of real production agent sessions with built-in evaluators
(helpfulness, faithfulness, tool selection) and a QuickRead-specific judge; a Bedrock Evaluations job scores
the golden set with Bedrock's built-in judges; Application Signals service level objectives track web
availability and latency; a CloudWatch Synthetics canary logs in to the web view every hour.

**Why this priority**: valuable and very "AWS", but each piece needs live verification first, and the
foundation in Stories 1-4 is a prerequisite (online evaluation reads the traces from Story 2). Not in the
first pull request.

**Independent Test**: each piece is a separate later change with its own live check.

### Edge Cases

- **Telemetry must never break the product.** If the tracing layer or exporter is unavailable or
  misconfigured, the digest still runs and the email still goes out; observability failures are logged, not
  raised.
- **Trace context does not cross a boundary** (for example the runtime ignores it): the agent's spans still
  exist under their own trace, and the runtime session id on both sides joins them.
- **The judge model is unavailable or rate-limited during live evals**: the run fails clearly with the
  reason; it never reports a pass it did not measure.
- **Golden data drifts from the code** (for example a topic field is renamed): the offline integrity check
  fails on the pull request that caused it.
- **Secrets in telemetry**: the web password, cookies and the cookie key never appear in logs, spans or
  metrics.
- **Account-wide settings**: model invocation logging and Transaction Search are per account and region; the
  spec assumes this account has no other workload that relies on different settings.
- **Cost runaway**: span volume and log retention are bounded so a bug that loops cannot run up a large bill
  unnoticed (the existing monthly budget alert remains the backstop).

## Requirements *(mandatory)*

### Tracing (Story 2)

- **FR-001**: The daily and web Lambdas MUST emit OpenTelemetry traces through ADOT, with X-Ray active
  tracing and CloudWatch Application Signals enabled, covering their AWS SDK calls.
- **FR-002**: The AgentCore Runtime MUST run the agents with ADOT so their spans, logs and AWS SDK calls
  (including Bedrock model calls) reach AgentCore Observability.
- **FR-003**: Each agent run MUST produce an `invoke_agent` span and each tool call an `execute_tool` span,
  with the OpenTelemetry GenAI attributes (operation name, agent name, provider, model, tool name, tool call
  id, summed input/output tokens, error type) plus the runtime session id; model calls MUST carry model id,
  token usage and finish reason.
- **FR-004**: A request from a Lambda into the runtime MUST carry its trace context so both sides join into
  one trace.
- **FR-005**: Telemetry (spans, logs, metrics) MUST NOT contain the web password, session cookies or the
  cookie key. Prompt and response text is recorded by model invocation logging (FR-009); whether agent spans
  also carry it follows the AgentCore/ADOT default (AgentCore Evaluations in Story 5 reads it from there).
- **FR-006**: CloudWatch Transaction Search MUST be enabled for the account and region from the
  infrastructure code, so all spans are searchable.

### Logs, metrics, alerts (Story 3)

- **FR-007**: Lambda logs MUST use Lambda's native JSON format, so every line carries the request id and can
  be queried by field.
- **FR-008**: The daily run MUST emit one Embedded Metric Format line per run with articles collected,
  already-sent, candidates, digest items, feed errors, fallback (0/1) and agent call duration; a failed web
  chat MUST emit a chat-failure metric.
- **FR-009**: Bedrock model invocation logging MUST record every model call's text input and output to a
  CloudWatch log group with bounded retention (30 days).
- **FR-010**: Alarms MUST email the owner when: the daily run errors; no daily run happened in a day; a
  digest fell back; the web Lambda errors; web chat fails.
- **FR-011**: One CloudWatch dashboard MUST show the daily-run metrics, model usage, the agent runtime,
  Lambda health, recent errors and the golden-set scores.

### Golden dataset and evals (Story 1)

- **FR-012**: The repository MUST contain a synthetic, labelled golden dataset of about 100 cases (at least
  20 per area) covering: topics-agent requests (plain-English request → expected catalogue effect, including
  ambiguity, confirmation before removal, undo and prompt injection), ranking and non-interest filtering
  (labelled articles, including non-English and blocked ones), and summarization (source text, key facts
  the summary must keep, including injected instructions it must ignore).
- **FR-013**: One offline command MUST score the deterministic parts (ranking precision, non-interest leaks,
  English filter, reference summaries passing the same checks the live summaries get, dataset integrity)
  with no AWS access and fail below its bars.
- **FR-014**: One live command MUST run every golden case against the deployed model configuration and
  score: topics-agent exactness, deletions without confirmation, digest pick precision, must-include recall,
  non-interest leaks, summary faithfulness (judge model), key-fact coverage (judge model), and numbers in a
  summary that are absent from its source (deterministic); it MUST fail below its bars.
- **FR-015**: The live command MUST optionally publish each score to CloudWatch as a metric and write a
  machine-readable report.
- **FR-016**: Eval bars MUST live next to the runner in the repository; changing a bar is a reviewed change.

### Checks, CI and rules (Story 4)

- **FR-017**: One check command MUST run: Python lint and format check, Python type check, TypeScript lint,
  OpenTofu format/validate/test, OpenTofu lint, an infrastructure security scan, shell script lint, unit
  tests, web tests and build, and the offline evals. Tools that are not installed locally are reported as
  skipped; CI installs all of them.
- **FR-018**: CI MUST run the check command on every pull request and push to `main`, with no AWS
  credentials on pull requests.
- **FR-019**: After a successful deploy, CI MUST run the live evals with publishing on when the owner has
  enabled them, using the existing GitHub OIDC deploy identity with only the extra permissions the evals
  need; a failure there does not roll back the deploy.
- **FR-020**: Security-scan skips MUST be listed in one file, each with the rule id and reason.
- **FR-021**: CLAUDE.md, path-scoped agent rules and a new constitution principle MUST require: telemetry for
  new external or model calls, metrics for new outcomes worth alerting on, golden cases for new AI behaviour,
  no secrets or prompt text in spans or logs, and the check command passing before a pull request is ready.

### Cost and privacy

- **FR-022**: The added monthly AWS cost of observability at current volume (one daily run, a few chats a
  day, live evals once per merge) MUST stay under 5 USD.
- **FR-023**: New log groups MUST have a retention period; nothing new may be kept forever.

### Key Entities

- **Golden case**: id, area (topic chat, ranking, summary), the input (catalogue and messages, an article,
  or a source text), and the expected outcome (catalogue checks, a relevance label, or key facts).
- **Eval score**: metric name, value, bar, pass/fail, run time; printed, written to the report, optionally a
  CloudWatch metric.
- **Run metrics**: one record per daily run with the counts in FR-008.
- **Alarm**: condition, threshold, email action.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: From the CloudWatch console, the owner reaches any model call or tool call of this morning's
  run within one minute, inside a single trace that starts at the scheduled run (verified live after deploy).
- **SC-002**: The golden set has at least 100 cases, at least 20 per area, and the offline evals finish in
  under 60 seconds without credentials.
- **SC-003**: A live golden run costs under 1 USD and finishes in under 15 minutes.
- **SC-004**: A failed, missing or fallback daily run produces an alert email within one hour of the alarm
  period ending.
- **SC-005**: Every pull request runs all linters, tests and offline evals; a failure in any of them blocks
  the merge.
- **SC-006**: The meetup demo can show at least eight distinct AWS observability or evaluation capabilities
  on QuickRead's own traffic.
- **SC-007**: Observability adds under 5 USD a month to the AWS bill at current volume.

## Assumptions

- **First pull request scope**: Stories 1-4. Story 5 (AgentCore online evaluations, Bedrock Evaluations
  jobs, Application Signals SLOs, Synthetics canary) is a later phase; the plan lists it.
- **Live verification**: this session has no AWS credentials. Infrastructure is checked with `tofu validate`
  and mocked `tofu test`; tracing logic with in-memory exporters. Whether traces join across the runtime
  boundary, the ADOT layer version, and the dashboard rendering are verified live after the deploy.
- **Deploy identity**: the GitHub deploy role (`infra/ci`) is re-applied by hand from Kornel's machine before
  this merges, because the stack gains new resource types (alarms, SNS, dashboard, X-Ray and Bedrock
  account settings).
- **Judge model**: the live judge stays Amazon Nova Pro on Bedrock (already used by `evals/live.py`), a
  different model from the one under test.
- **Live evals in CI** are opt-in through a repository variable, so merging this does not start paying for
  Bedrock calls before Kornel enables it.
- **Application Signals discovery** is a one-time account action documented in `infra/README.md`.
- **Alert channel**: email through SNS to the owner's address (the address SES and the budget already use);
  the subscription needs one confirmation click.
- **Dataset is synthetic**: articles use `eval.example` URLs and invented but realistic facts, English plus a
  few non-English items for the language filter.
