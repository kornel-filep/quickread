# Feature Specification: Prompt caching for the agents

**Feature Branch**: `claude/project-thread-u4g2fx` | **Created**: 2026-11-30 | **Status**: Draft

**Input**: Kornel (project thread "Add AgentCore Evaluations, Optimization and prompt caching", 2026-11-30): "Add prompt
caching yes. Think of these from the perspective of the talk", the ~45-minute talk on Quality Engineering on AWS built
on the QA dashboard (specs/016, 018, 019). This is the first of three specs from that request. The other two are
AgentCore Evaluations next to the homemade evals and AgentCore Optimization.

**Today**: every agent turn sends the model the system prompt and the whole conversation so far. For the digest agent
that means today's brief (topics plus up to 40 candidates with excerpts of up to 1,000 characters), every article it
has read and every tool result. A run of 5 to 10 turns pays for the same brief 5 to 10 times. The podcast agent and
the topic chat do the same on a smaller scale. Nothing marks the unchanged start of the conversation as reusable, so
every input token is billed at the full input price. Cost is estimated per run (specs/014, 019) but never per
production digest, so a saving could not be shown anyway.

**Why now**: caching is the cheapest quality-neutral change there is, and the talk needs a "same quality, lower
cost" example next to its "change one thing, measure the effect" prompt experiments. The QA dashboard can already
compare two runs, so a run with caching and a run without it make that slide.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Agents reuse the unchanged start of every conversation (Priority: P1)

Each agent call marks what it repeats from the previous turn (system prompt, brief, earlier turns) as cacheable. The
model provider then bills those tokens at its cache rate instead of the full input rate. The agents' answers,
validation and retries stay as they are.

**Why this priority**: it is the feature. Every other story only shows its effect.

**Independent Test**: run the golden live evals on the default model twice, once with caching and once without. The
cached run reports cached input tokens and a lower estimated cost. Its scores stay within normal run-to-run variation
of the uncached run.

**Acceptance Scenarios**:

1. **Given** caching is on and a digest run takes several turns, **When** the run finishes, **Then** every turn after
   the first reads the repeated part of its input from the cache, and the run's usage shows cached tokens read and
   written.
2. **Given** caching is on, **When** an agent turn is sent, **Then** the model receives the same system prompt, tools
   and conversation as without caching, apart from the cache marks.
3. **Given** a topic chat session that lasts several requests, **When** caching is on, **Then** the stored
   conversation holds no cache marks, so a later request never sees an earlier request's marks or exceeds the
   provider's limit on marks per request.
4. **Given** the input before a mark is shorter than the provider's minimum for caching, **When** the turn is sent,
   **Then** the turn succeeds and is billed normally.
5. **Given** a Claude model under test (Anthropic API, specs/013), **When** caching is on, **Then** the run succeeds,
   and Claude's own cache is used and counted where the input is long enough.

---

### User Story 2 - Compare a run with and without caching on the QA dashboard (Priority: P1)

In the QA dashboard's run form, Kornel sees a "Prompt caching" switch, on by default. He starts one run with it on
and one with it off. The run list, run page and comparison show which runs had caching. The usage on the run page
and in the comparison shows cached tokens read and written, and the estimated cost counts them at their own prices.

**Why this priority**: this is the slide. It shows the saving in the tool the talk already uses, so the audience sees
what changed (one switch) and what it bought (cost) while quality stays the same.

**Independent Test**: start two summaries runs on the same model, one with caching and one without, then compare
them. The setup table shows caching differs, and the cached run's cost is lower while its quality scores stay close.

**Acceptance Scenarios**:

1. **Given** the run form, **When** Kornel starts a run without touching the switch, **Then** the run uses caching and
   its list entry and page say so.
2. **Given** the switch turned off, **When** the run finishes, **Then** its page says caching was off and it reports no
   cached tokens.
3. **Given** two compared runs that differ only in caching, **When** the comparison loads, **Then** the setup table
   marks caching as differing and the usage rows show both runs' cached tokens and costs.
4. **Given** a run made before this feature, **When** it is shown or compared, **Then** its caching is shown as not
   recorded, not as on.
5. **Given** a hand-made run request whose caching value is not true or false, **When** it is sent, **Then** it is
   refused with the reason.

---

### User Story 3 - See what a production digest costs (Priority: P2)

Every daily digest and podcast records its agent tokens (input, cached read, cached write, output) and estimated cost
next to its other run metrics. The QA dashboard's history page shows the digest's daily agent cost as a production
measure from the first run after the deploy. Production caches from that same deploy and nothing recorded the cost
before it, so the with-and-without comparison comes from the QA runs (story 2); production shows what a digest costs
on real news, day by day, and how much of its input came from the cache.

**Why this priority**: a saving measured on golden cases is a lab result. The production numbers show caching at work
on real news. It is P2 because the QA comparison (story 2) works without it.

**Independent Test**: after the deploy, the next daily run's metrics include the digest agent's tokens and cost, and
the history page shows a "Digest agent cost" point for that day.

**Acceptance Scenarios**:

1. **Given** a daily run whose digest agent answered, **When** the run finishes, **Then** its metrics include the
   agent's input, cached-read, cached-write and output tokens and its estimated cost in USD.
2. **Given** a daily run whose digest agent call failed (fallback digest), **When** the run finishes, **Then** the run
   still sends its email and records zero agent tokens and cost instead of failing.
3. **Given** days before this feature, **When** the history page loads, **Then** the cost measure starts on the first
   day it was recorded, with no invented earlier values.

### Edge Cases

- The provider rejects the cache marks for a model, for example one that does not support caching. Caching applies
  only to models known to support it, and any other model runs exactly as today.
- The cached prefix grows past the provider's caching limit. Nova caches at most about 20,000 tokens, and a long
  digest run can pass that. The turn must still succeed, with the part past the limit billed normally.
- A turn that retries after malformed model output changes the last message. The retry must still be a valid request,
  and the cache must not hide the change.
- A guardrail-screened run (specs/007) uses the same agent calls. Caching must not change what the guardrail checks.
- A run in a pull-request stack (specs/017) uses the runtime's default, so caching is on, and the eval gate's cost rows
  show it.
- The cache lifetime is a few minutes. The daily digest runs once a day, so each run starts cold and reuses its own
  prefix within the run only.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Every agent model call MUST mark the stable start of its input as cacheable when caching is on: the
  system prompt, and the conversation up to and including its latest message. The marks MUST stay within the
  provider's limit on marks per request.
- **FR-002**: The marks MUST NOT change anything else in what the model receives. They MUST NOT be stored in the
  agents' conversations, including topic chat sessions that span requests.
- **FR-003**: Caching MUST apply only to models that support it: the Nova models on Bedrock, and the Claude models on
  the Anthropic API, where the marks become Claude's own cache markers. Any other model MUST be called exactly as
  today.
- **FR-004**: Caching MUST be on by default, in production and in every eval run. It MUST be switchable off for one run
  of the live evals, and for one QA dashboard run.
- **FR-005**: Token metering MUST count cached input tokens read and written separately from other input tokens. The
  estimated cost MUST price them at the model's cache-read and cache-write prices, and use the normal input price when
  a model has no cache price on record.
- **FR-006**: Every live eval report MUST record whether caching was on and the cached tokens read and written, next to
  the existing token and cost rows.
- **FR-007**: The QA dashboard MUST offer the caching switch in its run form, on by default. It MUST show each run's
  caching on the run page and in the comparison's setup table (on, off, or not recorded for older runs) and in the run
  list (on or off), and it MUST refuse a run request whose caching value is not a boolean.
- **FR-008**: Each agent span MUST record the cached input tokens read and written, next to its existing token counts,
  following the OpenTelemetry GenAI conventions.
- **FR-009**: Each daily run MUST record the digest agent's and the podcast agent's tokens (input, cached read, cached
  write, output) and estimated cost in its run metrics and in the quality ledger. A missing or failed agent answer
  records zeros and never fails the run.
- **FR-010**: The QA dashboard's history page MUST show the digest agent's daily cost as a production measure.
- **FR-011**: Agent behaviour MUST NOT change: same prompts, tools, validation, retries and limits. Because caching
  leaves outputs unchanged by design, no golden case is added. The eval gate's baseline comparison and the
  with-and-without QA comparison are the regression check.

### Key Entities

- **Token usage**: per model, the input tokens billed at the full rate, the cached input tokens read and written,
  the output tokens, the guardrail text units and the estimated cost. It is extended from the usage that runs report
  today (specs/014, 019).
- **Run setup**: what a QA run was started with (model, judge, guardrail, edited prompts, label), now with prompt
  caching on or off.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: On the golden ranking and summaries evals with the default model, a cached run's estimated agent input
  cost is at least 30% below an uncached run on the same commit.
- **SC-002**: The cached run's quality scores stay within the eval gate's normal slack of the uncached run, and no
  score falls below its bar because of caching.
- **SC-003**: From the first daily run after the deploy, every daily run records its digest agent cost, and the history
  page charts it from that day on (no values for earlier days).
- **SC-004**: In the QA dashboard, Kornel can start a cached and an uncached run and compare them in under a minute of
  clicks, and the cost difference shows on the comparison page.
- **SC-005**: No agent run fails because of caching: no extra errors in the agents' runs and evals after the deploy.

## Assumptions

- Prices: the cache-read and cache-write prices for Nova 2 Lite and the other models come from the AWS and Anthropic
  price lists at implementation time. Where a price cannot be confirmed, the estimate uses the full input price and the
  plan says so, so the cost estimate never understates.
- The provider's cache lasts about five minutes. That is enough for the turns of one agent run. QuickRead does not
  share a cache across runs or days, and nothing tries to keep the cache warm.
- Bedrock and Anthropic cache automatically at the marks. QuickRead needs no new AWS resource, permission or setting,
  so this change involves no infrastructure beyond what the QA run switch passes to the run.
- The judge (Nova Pro, one call per batch of cases) repeats little within a run, so it is left uncached.
- Kornel's request, the constitution (principles II, V and VI) and project memory settle the open choices: caching on
  by default, a per-run switch rather than a production toggle, and cost made visible in production. No clarification
  questions are needed.
