# Feature Specification: AgentCore Evaluations next to the homemade evals

**Feature Branch**: `claude/project-thread-u4g2fx` | **Created**: 2026-11-30 | **Status**: Draft

**Input**: Kornel (project thread "Add AgentCore Evaluations, Optimization and prompt caching", 2026-11-30): "lets add
AgentCore Evaluation to QuickRead and its testing capabilities. But we would still want to keep our older style homemade
evals. [...] it is still going to be interesting to compare [...] the usage of AgentCore Evaluation vs our own homemade
evals." The second of three specs from that request (specs/022 prompt caching, this one, then AgentCore Optimization),
for the ~45-minute talk on Quality Engineering on AWS.

**Today**: the golden live evals (specs/006, 014) run the agents on synthetic golden cases and score them with
QuickRead's own checks: deterministic checks (pick precision and recall, non-interest leaks, numbers in the source,
expected topic changes) and QuickRead's judge (one rubric for faithfulness and key-fact coverage).
The QA dashboard (specs/016, 018, 019) starts these runs, shows their reports, compares runs and charts the quality
ledger. AWS's managed alternative, AgentCore Evaluations, scores agent traces with built-in judges, takes ground truth
(an expected response, assertions, an expected sequence of tool calls) and runs custom judges. QuickRead does not use
it.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Score a golden run with AgentCore's evaluators, using the golden cases as ground truth (Priority: P1)

When Kornel starts a QA dashboard run (or a live eval run on the command line) with "AgentCore Evaluations" switched
on, every agent run that the golden cases make is also scored by AgentCore's built-in evaluators. The golden case's
own expectations go along as ground truth: a summary case's reference summary as the expected response and its key
facts as assertions, the ranking case's interested and not-interested stories as assertions, and a topic chat's
expected catalogue changes as assertions. The report lists each evaluator's results per section next to the homemade
metrics.

**Why this priority**: it is the feature. Every other story reads these results.

**Independent Test**: start a summaries run with AgentCore on. The run page shows AgentCore rows (for example
faithfulness, correctness against the reference and goal success against the key facts) with a score and the number
of cases scored, and the homemade metrics, bars and pass or fail are the same kind of result as in a run with it off.

**Acceptance Scenarios**:

1. **Given** AgentCore on and the summaries section, **When** the run finishes, **Then** the report has one row per
   AgentCore evaluator with its mean score and the count of cases it scored, marked as AgentCore and informational.
2. **Given** AgentCore off (the default), **When** a run finishes, **Then** nothing is sent to AgentCore and the report
   says AgentCore was off.
3. **Given** AgentCore on and one case's evaluation fails (throttled, refused, unknown evaluator), **When** the run
   finishes, **Then** that case is listed as not scored with the reason, every other case is scored, and the run's
   homemade metrics and pass or fail are unchanged.
4. **Given** an agent run that produced no answer (an error or a held-back article), **When** AgentCore scores the
   section, **Then** the case is scored on what the agent did or marked as not scored with the reason; it never
   crashes the section.

---

### User Story 2 - See where AgentCore and the homemade evals agree, and what each costs (Priority: P1)

On the run page, every pair of checks that judge the same thing on the same agent run is shown side by side:
AgentCore's faithfulness against QuickRead's summary faithfulness judge, AgentCore's correctness and goal success
against key-fact coverage and the pick checks, AgentCore's goal success against the topic chats' end-state checks.
Each pair shows per-case agreement (both pass, both fail, only AgentCore fails, only QuickRead fails), the
agreement rate, and the cases where they disagree, with both verdicts and AgentCore's explanation. The usage shows the
AgentCore evaluators' tokens and estimated cost apart from the agents' and the homemade judge's, and how long each
grader took.

**Why this priority**: this is the slide. "Homemade evals or AWS's managed evals?" is answered with the same runs,
graded twice: where they agree, what each catches that the other misses, and what each costs.

**Independent Test**: start a summaries run with AgentCore on and open its page. The faithfulness pair shows an
agreement rate and lists any disagreeing case with both verdicts; the usage shows an AgentCore cost next to the judge
cost.

**Acceptance Scenarios**:

1. **Given** a run with AgentCore on, **When** its page loads, **Then** each pair shows its four agreement counts, the
   agreement rate and the disagreeing cases with both verdicts and AgentCore's explanation.
2. **Given** the same run, **When** its usage is shown, **Then** the AgentCore evaluators' tokens, estimated cost and
   elapsed time appear separately from the agents' and the homemade judge's.
3. **Given** two compared runs, one with AgentCore on and one off, **When** the comparison loads, **Then** the setup
   table marks AgentCore as differing, and the homemade metrics compare as usual.
4. **Given** runs with AgentCore on over several days, **When** the history page loads, **Then** the AgentCore scores
   and agreement rates are charted like the other eval metrics.

---

### User Story 3 - Run QuickRead's own judge rubric inside AgentCore (Priority: P2)

QuickRead's judge rubric also exists in AgentCore as a custom evaluator, built from the same prompt text and on the
same default judge model. A run with AgentCore on scores the summaries with it too, so the talk can show one rubric
graded by QuickRead's code and by AgentCore, and whether they give the same verdicts. The AgentCore Optimization
feature that follows uses this evaluator as "QuickRead's signal".

**Why this priority**: it separates "different rubric" from "different machinery" when the two graders disagree, and
the next feature needs it. Built-in evaluators alone already make the comparison (story 2), so it is P2.

**Independent Test**: after the deploy, start a summaries run with AgentCore on. The report has a row for the
QuickRead-rubric evaluator and its agreement with the homemade judge.

**Acceptance Scenarios**:

1. **Given** the deployed infrastructure, **When** the custom evaluator is read back, **Then** its instructions come
   from the same rubric text as the homemade judge and its model is the default judge model.
2. **Given** a change to the judge rubric in the code, **When** it is deployed, **Then** the custom evaluator changes
   with it: there is one source of truth.
3. **Given** a QA run whose judge is not the default judge model, **When** the run reports the custom evaluator's
   results, **Then** it says which model each grader used.

### Edge Cases

- A pull-request eval-gate run (specs/017) sends its agent calls to a deployed stack, so the conversation is not in
  the eval process. AgentCore evaluation needs the conversation, so it is refused for stack runs, as edited prompts
  are, and the gate is unchanged.
- AgentCore takes at most ten targets per request. An agent run with more traces or tool calls is evaluated in
  batches of ten.
- AgentCore is down or not permitted: every case is reported as not scored with the reason, and the run still
  finishes with its homemade results.
- An evaluator's result has no value (an error code instead) or ignores a reference field: the case is not scored, or
  scored with the field noted as ignored.
- A built-in evaluator is renamed or missing in the region: the run reports it as not available.
- The red-team, guardrail, dedup and recall sections are out of scope for AgentCore in this feature (no matching
  built-in grader or no agent run); their results are unchanged.
- The agents' answers include article text and summaries of synthetic golden articles. Only those go to AgentCore;
  production telemetry and logs do not change.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: A live eval run MUST be able to score each agent run of the ranking, summaries, podcasts and topic chat
  sections with a configured set of AgentCore built-in evaluators, on demand, when AgentCore is switched on for that
  run. It MUST be off by default.
- **FR-002**: Each evaluation MUST carry the golden case's expectations as AgentCore ground truth where the case has
  them: an expected response and assertions.
- **FR-003**: AgentCore results MUST be informational: they MUST NOT change any homemade metric, bar, failure list,
  the run's pass or fail, or the eval gate's verdict.
- **FR-004**: For each pair of checks that judge the same thing on the same agent run, the report MUST give both
  verdicts per case, the four agreement counts, the agreement rate, and the disagreeing cases with AgentCore's
  explanation.
- **FR-005**: The report MUST record the AgentCore evaluators' tokens, estimated cost and elapsed time apart from the
  agents' and the homemade judge's, and the homemade judge's elapsed time.
- **FR-006**: QuickRead's judge rubric MUST exist as an AgentCore custom evaluator built from the same rubric text and
  the default judge model, deployed with the infrastructure, and a run with AgentCore on MUST score the summaries with
  it.
- **FR-007**: The QA dashboard MUST offer an "AgentCore Evaluations" switch in its run form, off by default, and show
  it in the run list, on the run page and in the comparison's setup table (on, off, or not recorded for older runs).
  The run page MUST show the agreement of each pair (FR-004). A run request whose AgentCore value is not a boolean MUST
  be refused.
- **FR-008**: AgentCore scores and agreement rates MUST land in the quality ledger with the run's other metrics, so
  the history page charts them.
- **FR-009**: An AgentCore failure (permission, throttling, unknown evaluator, malformed result, timeout) MUST be
  reported per case and MUST NOT fail, hang or slow the run beyond a fixed time limit for the AgentCore part.
- **FR-010**: Only the golden runs' own conversations MUST go to AgentCore. Production telemetry and logs MUST NOT
  change, and no secret ever goes to AgentCore.
- **FR-011**: The homemade evals MUST stay as they are: same cases, checks, judge, bars, gate and ledger records.

### Key Entities

- **AgentCore result**: per agent run and evaluator, a score, a label, an explanation, the tokens used, or the reason
  it was not scored.
- **Check pair**: a homemade check and an AgentCore evaluator that judge the same thing, with per-case verdicts from
  both and their agreement.
- **Run setup**: what a QA run was started with (model, judge, guardrail, prompt caching, edited prompts, label), now
  with AgentCore on or off.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A QA run with AgentCore on reports AgentCore results for at least 90% of the agent runs in its chosen
  sections.
- **SC-002**: From a run's page, Kornel can show the faithfulness agreement rate and the disagreeing cases with both
  verdicts in under a minute.
- **SC-003**: AgentCore adds at most 10 minutes to a full QA run (all four agent sections).
- **SC-004**: Every run with AgentCore on shows what the AgentCore part cost, next to the cost of the agents and the
  homemade judge.
- **SC-005**: A run with AgentCore on and one without, on the same commit and settings, have homemade scores within
  the eval gate's normal run-to-run slack: AgentCore never changes what it grades.

## Assumptions

- On demand only: the golden runs are scored in the eval process with the conversation it already holds. AgentCore's
  online evaluation of production traces is a later feature, because it needs message content in production telemetry,
  which the project's telemetry rules keep out of spans and logs today. AgentCore's dataset
  evaluation is in preview and stays out.
- The plan picks the built-in evaluators (trace, session and tool levels: faithfulness, correctness, goal success,
  helpfulness, tool selection) and the span format AgentCore reads for QuickRead's own agent loop from AWS's
  documentation; the first QA run with AgentCore on checks them live. Trajectory matching is left out: the golden
  chats state the expected outcome, not the tool path, and adding tool paths would change the golden set.
- The custom evaluator uses the default judge model (Nova Pro). A QA run that picks another judge still gets the
  custom evaluator on the default model, and the run says so.
- Off by default keeps the cost and duration of every existing run, the PR gate and the post-deploy evals unchanged;
  Kornel switches it on for the runs he wants to show.
- No golden case is added or changed: the feature adds a second grader, not a behaviour change of an agent (FR-011).
- Kornel's request, the constitution (principles II, V and VI) and project memory settle the open choices; no
  clarification questions are needed.
