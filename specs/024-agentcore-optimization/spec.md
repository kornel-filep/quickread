# Feature Specification: AgentCore Optimization with and without QuickRead's checks

**Feature Branch**: `claude/project-thread-u4g2fx` | **Created**: 2026-11-30 | **Status**: Draft

**Input**: Kornel (project thread "Add AgentCore Evaluations, Optimization and prompt caching", 2026-11-30): "Also add
AgentCore Optimization. [...] Think of these from the perspective of the talk. Dont throw out past things, it is still
going to be interesting to compare AgentCore Optimization with and without our stuff". The third of three specs from
that request (specs/022 prompt caching, specs/023 AgentCore Evaluations, then this one), for the ~45-minute talk on
Quality Engineering on AWS.

**Today**: QA dashboard runs (specs/016) run the golden live evals on the deployed commit. A run can use edited agent
prompts (prompt experiments, specs/019), can be graded a second time by AgentCore's evaluators (specs/023), and two to
four runs can be compared side by side with their prompt differences (specs/018). Better prompts come from Kornel's own
edits. AWS's AgentCore Optimization proposes a better system prompt from an agent's recorded conversations, aiming at
the score of one chosen grader. QuickRead does not use it.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Ask AgentCore for a better prompt from a golden run (Priority: P1)

When Kornel starts a QA dashboard run (or a live eval run on the command line) and asks it to recommend a prompt for
one agent (digest, podcast or topics) with one signal, AgentCore receives the conversations that agent had in this
run's golden cases and the prompt it ran with, and proposes a new system prompt that should score higher on that
signal. The run page shows the proposed prompt, AWS's explanation of the change and a line-by-line difference against
the prompt the run used.

**Why this priority**: it is the feature. The other stories verify and compare what it proposes.

**Independent Test**: start a summaries run that asks for a digest prompt with AgentCore's faithfulness as the signal.
When it finishes, the run page shows the recommended digest prompt, the explanation, the signal, the number of
conversations used and the difference against the digest prompt of the run; the homemade results are the same kind of
result as in a run without the request.

**Acceptance Scenarios**:

1. **Given** a run with the summaries section that asks for a digest prompt, **When** the run finishes, **Then** the run
   page shows the recommended prompt, AWS's explanation, the signal, how many conversations were used and the
   difference against the run's digest prompt.
2. **Given** a run that used an edited digest prompt, **When** it asks for a digest prompt, **Then** the recommendation
   starts from the edited prompt and the difference is shown against it.
3. **Given** a recommendation that is refused, fails or does not finish within its time limit, **When** the run
   finishes, **Then** the run page says so with the reason, and the homemade results, bars and pass or fail are those
   the run would have had without the request.
4. **Given** a run that asks for no recommendation (the default), **When** it runs, **Then** nothing is sent for a
   recommendation and the run behaves exactly as before.
5. **Given** a recommendation identical to the prompt the run used, **When** the run page loads, **Then** it says that
   AgentCore proposed no change.

---

### User Story 2 - Verify a recommended prompt with both graders in one click (Priority: P1)

From the recommendation, one click starts a follow-up run that gives the agent the recommended prompt and keeps every
other setting of the source run, with AgentCore Evaluations on. Comparing the source run with the follow-up run then
shows, metric by metric, how the candidate did against the baseline on QuickRead's homemade checks and on AgentCore's
evaluators, and the prompt difference behind it.

**Why this priority**: a proposed prompt is a claim. The talk's point is that the claim is tested by the golden set and
by AWS's own evaluators before anyone believes it.

**Independent Test**: on a finished run with a recommendation, press the button. A new run starts with the recommended
prompt, labelled with its source; once it finishes, comparing the two runs marks the prompt as the setting that
differs and lines up every homemade metric and AgentCore score for both runs.

**Acceptance Scenarios**:

1. **Given** a finished run with a recommendation, **When** Kornel starts the follow-up run, **Then** the new run uses
   the same sections, model, judge, guardrail and prompt caching, the source run's edited prompts with the recommended
   prompt for that agent, AgentCore Evaluations on, no recommendation of its own, and a label naming the agent, the
   signal and the source run.
2. **Given** the source run and its follow-up run, **When** they are compared, **Then** the setup marks the agent's
   prompt as differing, the prompt difference shows the recommended change, and each homemade metric and AgentCore
   score is shown for both runs with the change against the source run.
3. **Given** the follow-up run, **When** it finishes, **Then** its homemade metrics meet or miss their bars like any
   run's: a recommended prompt gets no exemption.

---

### User Story 3 - Compare AgentCore Optimization with and without QuickRead's checks (Priority: P2)

The signal decides what AgentCore optimizes for. With an AgentCore built-in evaluator as the signal, the
recommendation is AWS's alone. With QuickRead's own judge rubric as the signal (the AgentCore custom evaluator of
specs/023), AgentCore optimizes toward QuickRead's definition of a good summary. Two recommendations from the same
baseline, one per signal, each verified by both graders and compared with the baseline on one page, show what QuickRead's
checks add: in what they optimize for, and in what they catch when verifying.

**Why this priority**: it is the comparison Kornel asked for. It needs story 1 and 2, and QuickRead's rubric as an
AgentCore evaluator from specs/023, which ships separately.

**Independent Test**: from one baseline run, get a digest recommendation with AgentCore's faithfulness and one with
QuickRead's judge rubric, verify both, and compare the baseline with the two follow-up runs: one page shows all three.

**Acceptance Scenarios**:

1. **Given** the digest agent, **When** Kornel picks a signal, **Then** he can choose AgentCore's evaluators or
   "QuickRead judge rubric"; for the podcast and topics agents only AgentCore's evaluators are offered (QuickRead's
   rubric judges digest summaries).
2. **Given** the QuickRead judge rubric as the signal before its AgentCore evaluator is deployed, **When** the run
   finishes, **Then** the recommendation is reported as not available, with the reason.
3. **Given** a baseline and the follow-up runs of its two recommendations, **When** the three are compared, **Then**
   each candidate shows its change against the baseline on the homemade metrics and on the AgentCore scores.
4. **Given** a run page with a recommendation, **When** it loads, **Then** it names the signal and whose it is (AgentCore's
   or QuickRead's).

### Edge Cases

- The chosen agent does not run in the chosen sections (for example the topics agent without topic chats): the run is
  refused when it is started, with the reason.
- A pull-request eval-gate run sends its agent calls to a deployed stack, so the conversations are not in the eval
  process: a recommendation is refused for stack runs, as AgentCore Evaluations and edited prompts are.
- More conversations than the recommendation takes: the first 50 in run order are sent, and the report says how many.
- A golden case whose agent run failed before any model call has no conversation and is left out; a conversation that
  ended without an answer is sent, since failures are what an optimizer learns from.
- A golden case with a planted prompt injection (an injected summary, a topic chat with a pasted attack, a podcast built
  on an injected summary) is left out: AWS's prompt attack protection refuses the whole recommendation when one is in
  it (seen live on 2026-11-30). The report says how many were left out; if AWS still refuses, that is the reason shown.
- AWS's prompt attack protection also refuses the agent's own rules about untrusted text (seen live on 2026-12-01):
  they are held back from AWS and added back unchanged at the end of the recommended prompt, and the run page says so.
- AWS's limit on concurrent recommendations is reached, the request is throttled or refused: reported as the reason.
- A run asks for a recommendation and AgentCore Evaluations is off: the recommendation still runs; the follow-up run
  turns AgentCore Evaluations on.
- The deployed commit changed between the source run and its follow-up run: the comparison's setup shows the commit as
  differing, as for any two runs.
- Only the golden runs' synthetic conversations go to AWS; production telemetry and logs do not change.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: A live eval run MUST be able to request one system prompt recommendation for one agent (digest, podcast
  or topics) with one signal. It MUST be off by default, and MUST be refused when the run's sections do not run that
  agent (digest: summaries or ranking; podcast: podcasts; topics: topic chats) and for deployed-stack runs.
- **FR-002**: The recommendation MUST start from the system prompt the run gave that agent (production or edited) and
  MUST use that agent's conversations from this run's golden cases, at most 50, leaving out the golden cases with a
  planted prompt injection; the report MUST say how many were left out.
- **FR-003**: The signal MUST be one of a fixed list per agent of graders that give a numerical score: AgentCore
  built-in evaluators, and for the digest agent QuickRead's judge rubric as the AgentCore custom evaluator (specs/023).
- **FR-004**: A recommendation MUST be informational: it MUST NOT change any metric, bar, failure list, the run's pass
  or fail, the eval gate's verdict, the run's ledger records, or any production prompt.
- **FR-005**: The run's report MUST record the recommendation: agent, signal and the grader behind it, the number of
  conversations sent, status, the recommended prompt, AWS's explanation, elapsed time, and the reason when it was not
  produced. A failure (refused, throttled, over a limit, malformed answer, time limit) MUST be reported without failing
  the run, and the recommendation MUST NOT hold the run beyond a fixed time limit.
- **FR-006**: The QA dashboard run form MUST offer "Recommend a prompt" (agent and signal), off by default. A run
  request whose recommendation is not an agent with one of that agent's signals, or whose sections do not run that
  agent, MUST be refused. The run list, the run page and the comparison's setup table MUST show the request (agent and
  signal, off, or not recorded for older runs).
- **FR-007**: The run page MUST show the recommended prompt, AWS's explanation, the signal and whose it is, the number
  of conversations used, the difference against the run's prompt, and the reason when there is no recommendation.
- **FR-008**: The run page MUST start the follow-up run of a recommendation in one action: the source run's sections,
  model, judge, guardrail and prompt caching, the source run's edited prompts with the recommended prompt for the
  agent, AgentCore Evaluations on, no recommendation, and a label naming the agent, the signal and the source run.
- **FR-009**: The run page MUST say what a recommendation costs as AWS prices it: no charge for the recommendation
  itself; the evaluations it runs are billed at the grader's price.
- **FR-010**: Only the golden runs' own conversations MUST go to AWS. Production telemetry and logs MUST NOT change, and
  no secret ever goes to AWS.
- **FR-011**: The homemade evals MUST stay as they are: same cases, checks, judge, bars, gate and ledger records.

### Key Entities

- **Recommendation request**: the agent and the signal a run was started with, or none.
- **Recommendation**: per run, the agent, the signal and its grader, the conversations sent, the status, the
  recommended prompt and AWS's explanation, the elapsed time, or the reason there is none.
- **Follow-up run**: a QA run started from a recommendation, with the recommended prompt as an edited prompt and a label
  pointing at its source run.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: From a finished run with a recommendation, Kornel can show the proposed change (difference and
  explanation) and start its follow-up run in under a minute.
- **SC-002**: A recommendation adds at most 20 minutes to a run; a run without one takes as long and costs as much as
  before.
- **SC-003**: For each follow-up run, one comparison page answers "did AgentCore's evaluators and QuickRead's checks
  both say it is better?": every homemade metric and every AgentCore score of the source and follow-up runs, with the
  change, is on that page.
- **SC-004**: No recommended prompt reaches production without a reviewed change: zero production prompt changes come
  from this feature.
- **SC-005**: At least 4 of the first 5 recommendation requests on golden runs finish within the time limit with a
  recommendation.

## Assumptions

- System prompt recommendations only. AgentCore's tool description recommendations need the agents' tool descriptions
  to be editable per run, which they are not today (they are code); A/B tests need live traffic split between two
  versions, and QuickRead makes one digest a day; configuration bundles version prompts that QuickRead keeps in git and,
  per QA run, in the QA bucket; Insights are in preview. All four stay out.
- AWS's batch evaluation reads conversations from CloudWatch Logs, or invokes an agent hosted on AgentCore Runtime and
  reads its telemetry. QuickRead's telemetry carries no message content by rule (specs/006), so the follow-up golden
  run with AgentCore Evaluations on (specs/023, on demand) plays that part: the same evaluators per conversation, plus
  the golden ground truth and the homemade checks.
- The conversations come from the golden cases, not production: production keeps no conversation content, and the
  golden cases carry the known traps (injections, numbers, non-interests) a prompt must handle.
- Signals per agent, the first being the default: digest: AgentCore faithfulness, AgentCore goal success, QuickRead
  judge rubric; podcast: AgentCore faithfulness, AgentCore goal success; topics: AgentCore goal success, AgentCore
  helpfulness. These are the graders of specs/023 that give a numerical score and fit the agent's job.
- One recommendation per run. A follow-up run asks for none; another round is another run started with a request.
- The recommendation runs while AgentCore grades the run (specs/023) and has a 20-minute limit from the end of the
  sections, inside the run's 60-minute build limit.
- Cost: AWS charges nothing for the recommendation and bills the evaluations it runs at the grader's price, about what
  grading the sent conversations once costs (cents for AgentCore's evaluators). The follow-up run costs what a run with
  AgentCore Evaluations on costs (about $3 to $4, specs/023).
- Recommendations stay in AWS after the run (no charge; they are the record of what AWS proposed).
- QuickRead's judge rubric as a signal needs the custom evaluator that specs/023 deploys in its second pull request;
  until then the run reports it as not available.
- Kornel's request, the constitution (principles II, V and VI) and project memory settle the open choices; no
  clarification questions are needed.
