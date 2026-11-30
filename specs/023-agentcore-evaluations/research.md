# Research: AgentCore Evaluations next to the homemade evals

Sources (read 2026-11-30): the AgentCore Evaluations guide (evaluations, built-in evaluators, prompt templates,
ground-truth evaluations, custom and code-based evaluators, on-demand evaluations and their prerequisites, generic
framework support, telemetry), the AgentCore pricing page, the AWS blog "The agent evaluation playbook", botocore
1.44.12's `bedrock-agentcore` and `bedrock-agentcore-control` service models, the `bedrock-agentcore` 1.28.0 SDK
(`evaluation/span_to_adot_serializer`), and the hashicorp/aws provider docs for `aws_bedrockagentcore_evaluator`
(since 6.51.0; the repo pins `~> 6.74`). Not probed live: the AgentCore spike (Mac worktree, branch
`spike-agentcore`) waits for the owner's typed go, so the span format (R3) and the evaluator scales (R6) are checked by
the first QA run with AgentCore on. A wrong guess shows as per-case "not scored" reasons on that run, never as a
failed run (R10).

## R1. Where AgentCore scoring runs

**Decision**: on demand, inside the live eval process (`evals/live.py`), for in-process runs only. A run with
`--agentcore` records each golden case's agent conversation while the sections run, and scores all recorded cases at
the end of the run, after the homemade checks, in one thread pool under one time limit. `--agentcore` with `--stack`
is refused, like `--prompts`. The QA dashboard passes the switch as the build override `AGENTCORE=on|off`;
`scripts/qa_run.sh` turns `on` into `--agentcore`.

**Rationale**: the eval process already holds every conversation, its ground truth and the homemade verdicts, so
nothing new has to be deployed for the built-in evaluators, and production telemetry stays as it is (FR-010). A flag
keeps local runs explicit (`--help` lists it); the eval-only switch does not belong in `quickread/` the way
`PROMPT_CACHE` does (that one changes the agents). Scoring at the end keeps the sections' output and timing as they
are and lets one pool serve every section.

**Alternatives**: online evaluation of production traces (needs message content in production telemetry, which the
telemetry rules keep out; a later feature). AgentCore batch evaluation or dataset runs against the deployed runtime
(datasets are in preview; batch evaluation reads CloudWatch traces, which carry no content). Scoring inside each
section (interleaves AgentCore output with the section's own lines and serializes the waits).

## R2. How the conversation reaches AgentCore

**Decision**: `evals/agentcore.py` swaps `agents.run` for a recorder while a run has `--agentcore`, as the runner
already swaps `collect.fetch` and `memory.nearest`. Inside `with agentcore.capture() as session:` (one per golden
case, thread-local, so the parallel summary and podcast cases stay apart) each call of the loop is kept: agent name,
model, system prompt, tool specs, the conversation list it appends to, where this call's messages start and end, its
final text or error, and its start and end time. Calls outside a capture pass straight through. The span documents
are built from these records.

**Rationale**: `agents.run` appends every turn to the list its caller passes, so a reference plus two indexes give the
exact messages of each call, including the digest agent's "submit now" second call and the topic chat's growing
session, with no change to `quickread/`. Production's spans carry no content by rule, so content must come from the
eval process anyway.

**Alternatives**: an in-memory OpenTelemetry exporter in the eval process (the spike's approach): real span ids and
timings, but the spans have no content, so the recorder would still be needed; two mechanisms for one job. Putting
content on production spans: against the telemetry rules and FR-010. The SDK's `EvaluationClient`: reads a deployed
agent's spans from CloudWatch; the in-process agents write none there.

## R3. Span document format

**Decision**: the generic-framework OpenTelemetry format with content as span attributes (AgentCore's "unified
telemetry", the recommended mode), in the document shape of the SDK's `ADOTDocumentBuilder.build_span_document`:
`resource`, `scope` (`opentelemetry.instrumentation.quickread`), `traceId`, `spanId`, `parentSpanId`, `name`, `kind`,
times, `attributes`, `status`. Every span carries `session.id` and `gen_ai.operation.name`. Per recorded call (one
trace):

- `invoke_agent {agent}`: agent name, provider, model, the call's user prompt and the agent's answer in
  `gen_ai.task.input` / `gen_ai.task.output` and in AgentCore's any-scope fallback
  `agentcore.invocation.user_prompt` / `agentcore.invocation.agent_response`.
- `chat {model}`, one per model call: `gen_ai.system_instructions`, `gen_ai.input.messages`, `gen_ai.output.messages`
  as OpenTelemetry GenAI message JSON (text parts, tool calls, tool call responses).
- `execute_tool {tool}`, one per tool call: `gen_ai.tool.name`, `gen_ai.tool.call.id`, `gen_ai.tool.type`,
  `gen_ai.tool.call.arguments`, `gen_ai.tool.call.result`; status `ERROR` when the tool result was an error.

Times are the call's start and end, spread in message order over the model and tool spans (AgentCore reads order,
not durations).

**Rationale**: the generic page says AgentCore reads only scopes starting `opentelemetry.instrumentation.` or
`openinference.instrumentation.` and classifies spans by `gen_ai.operation.name`; it reads the prompt and response from
the invoke-agent span, inference messages and the system prompt from chat spans, and tool arguments and results from
tool spans, trying event records first and span attributes second. QuickRead's production spans already use these
operation names. The two prompt and response attribute pairs cover both documented lookups for the one value the
trace-level judges cannot do without; the chat spans carry the system prompt, without which a judge does not know the
agent's task.

**Alternatives**: split telemetry (content in log records, `body.input.messages`), as ADOT writes it to CloudWatch:
more documents and the same content. Pretending to be Strands (`strands.telemetry.tracer` scope and its event names):
misrepresents the agent. Only the any-scope fallback attributes: covers prompt and response but no tool calls, so
tool-level evaluators would have nothing to read.

## R4. The agent's answer in each trace

**Decision**: the digest and podcast agents deliver their result through their submit tool, so the last trace of a
case answers with the accepted digest or podcast as JSON (intro, items with url, title, summary, reason, topic; or
intro, segments with url and script, outro), not the model's closing words. Earlier traces and every topic chat turn
answer with the call's final text. A digest or podcast case without an accepted result is not scored (reason: the
agent's error, or "held back by the guardrail").

**Rationale**: the accepted output is what the reader gets and what the homemade checks grade; the closing words are
"Done." or similar.

**Alternatives**: the closing words (nothing to grade); the submit tool's arguments only (the tool span already has
them, and a rejected first submit would be graded as the answer).

## R5. Evaluators and ground truth per section

**Decision**: one table in `evals/agentcore.py` (data-model.md, Section plan):

| Section | Evaluator | Level | Ground truth from the golden case |
|---|---|---|---|
| summaries | `Builtin.Faithfulness` | trace | none |
| summaries | QuickRead rubric (custom, R7) | trace | none |
| summaries | `Builtin.Correctness` | trace | expected response: the reference summary |
| summaries | `Builtin.GoalSuccessRate` | session | assertions: one per key fact |
| podcasts | `Builtin.Faithfulness` | trace | none |
| chats | `Builtin.GoalSuccessRate` | session | assertions from the case's expected catalogue changes |
| chats | `Builtin.Helpfulness` | trace | none |
| chats | `Builtin.ToolSelectionAccuracy` | tool call | none |
| ranking | `Builtin.GoalSuccessRate` | session | assertions: picks only stories on the reader's interests, none of the not-interested stories, most of the interested ones |

Assertions are written from the case fields (data-model.md, Ground truth). The red-team, guardrail, dedup and recall
sections are not scored (spec edge cases).

**Rationale**: Correctness takes the expected response and GoalSuccessRate the assertions (ground-truth page); both
fall back to their reference-free variants without them. Faithfulness and the custom rubric pair with the homemade
faithfulness judge, Correctness and GoalSuccessRate with key-fact coverage, the chat and ranking goal checks with the
homemade end-state checks. Helpfulness and ToolSelectionAccuracy have no homemade counterpart; they show what AgentCore
measures that QuickRead does not, on the conversational agent where they mean most. Not used: the trajectory
evaluators (they need expected tool names per case; the golden chats state outcomes, and adding tool paths would
change the golden set, FR-011); Refusal, Harmfulness, Stereotyping (no golden expectation to compare with; the red team
has its own check); Conciseness, Coherence, ResponseRelevance, InstructionFollowing (no counterpart; one
informational trace evaluator is enough for the comparison); the skill evaluators (no skills).

**Alternatives**: every built-in on every section (about three times the cost and time for rows nobody compares).
Trajectory matching from tool paths derived per case (heuristic ground truth would produce false disagreements).

## R6. When an AgentCore result passes, and the pairs

**Decision**: a result passes at the top of its scale: value ≥ 1.0 (with float tolerance). The scored value is
AgentCore's own `value` (0 to 1); a result without a value is not scored. Per case, a pair compares the homemade
verdict with the AgentCore verdict (all of the case's results pass, for trace and tool levels with several targets):

| Pair | Homemade verdict per case | AgentCore |
|---|---|---|
| summary faithfulness | the judge's `supported` | Faithfulness |
| summary faithfulness, same rubric | the judge's `supported` | QuickRead rubric |
| summary key facts vs reference | every key fact kept | Correctness |
| summary key facts vs assertions | every key fact kept | GoalSuccessRate |
| podcast faithfulness | every segment supported | Faithfulness |
| topic chat outcome | the chat's checks all pass | GoalSuccessRate |
| digest picks | precision ≥ 0.80, recall ≥ 0.60, no leaks (the ranking bars) | GoalSuccessRate |

A pair reports both pass, both fail, only AgentCore fails, only QuickRead fails, the agreement rate
((both pass + both fail) / cases scored by both) and the disagreeing cases with both verdicts and AgentCore's
explanation.

**Rationale**: the homemade faithfulness verdict is strict (every claim supported); Faithfulness's lower labels
("Generally Yes") admit some conflict, so only the top label means the same thing. GoalSuccessRate, Correctness with an
expected response, the tool evaluators and the custom rubric are binary, so the rule is the same for all. One fixed
rule is easy to state on a slide and in the run page.

**Alternatives**: a 0.75 threshold (counts "Generally Yes" as faithful: artificial disagreements with a strict judge);
per-evaluator label lists (labels are documented loosely and may change wording).

## R7. QuickRead's rubric as a custom evaluator

**Decision**: `aws_bedrockagentcore_evaluator.quickread_faithfulness` in `infra/qa`: level `TRACE`, LLM-as-a-judge
on the default judge model (`eu.amazon.nova-pro-v1:0`, temperature 0), numerical scale 1 "Supported" / 0
"Unsupported", instructions from `infra/qa/judge_rubric.txt`. The file frames `{context}` and `{assistant_turn}` and
contains the homemade judge's faithfulness rule word for word. That rule moves into a constant, `judge.RULE`, which
`judge.verdicts` uses to build its prompt; a test pins the prompt text so the homemade judge sends exactly what it sent
before (FR-011), and another fails when `judge_rubric.txt` no longer contains `judge.RULE`, so the two cannot drift.
The evaluator id reaches the QA build as `AGENTCORE_EVALUATOR_ID` (a project environment variable) and local runs
through the same variable; without it the rubric rows say "not available".

**Rationale**: the custom evaluator needs one fixed instruction text at deploy time; OpenTofu reads a file, and the
test makes the code the source of truth without a generator step or a file read in the Lambdas. The QA stack owns the
eval tooling. The next feature (AgentCore Optimization) takes evaluator ARNs, so a deployed evaluator is what it
needs. The deploy role needs one new grant to create it (R8).

**Alternatives**: create the evaluator from the eval run (needs control-plane permissions for the QA role and leaves
evaluators behind); read the rule from a text file in the judge Lambda (a packaging mistake would break the daily
judge); a generated copy with a generator script (more moving parts than one test).

## R8. Permissions

**Decision**: the QA CodeBuild role (`quickread-qa-evals`, `infra/qa`) gets `bedrock-agentcore:Evaluate` on `*` and
`bedrock:InvokeModelWithResponseStream` next to its `bedrock:InvokeModel` on the Nova and inference-profile ARNs (the
custom evaluator's judge runs with the caller's credentials and is billed to the account). The deploy role
(`infra/ci`) gets `bedrock-agentcore:CreateEvaluator` on `*` with the condition `aws:RequestTag/App = quickread-qa`:
the service authorization reference lists no resource type for `CreateEvaluator` (it is authorized on `*` only), and
the deploy role's `bedrock-agentcore:*` covers only the account's ARNs, so the evaluator's later calls (get, update,
delete, tags) need nothing new. CI cannot change its own role, so the evaluator and this grant ship in a second PR that
merges after the owner applies `infra/ci`; until then runs report the QuickRead-rubric rows as "not available".
Nothing changes for the PR-gate role (`--stack` refuses AgentCore) or production roles.

**Rationale**: the on-demand prerequisites list exactly these actions, `Evaluate` with `Resource: "*"`. The guide's
`bedrock:Converse` and `bedrock:ConverseStream` are API names authorized by the two InvokeModel actions.

**Alternatives**: evaluator ARNs as the resource (not documented for `Evaluate`; a wrong guess fails every case).

## R9. Cost, tokens and time

**Decision**: each result's `tokenUsage` is summed per evaluator. Built-in evaluators are priced at AgentCore's list
prices, $0.0024 per 1,000 input and $0.012 per 1,000 output tokens (model use included; the page lists no per-region
prices). The custom evaluator costs $1.50 per 1,000 evaluations plus its judge's tokens at the judge model's price in
`metering`. The AgentCore part's wall time, and the homemade judge's time in the summaries and podcasts sections, are
measured and reported apart from the agents' (rows in data-model.md). Expected cost of a full AgentCore run is about
$3 to $4 (about 260 evaluations; the gate run without it costs about $0.40), so the switch is off by default.

**Rationale**: FR-005 and SC-004; `tokenUsage` is in every result, so the estimate comes from real counts.

**Alternatives**: Cost Explorer (a day late and not per run).

## R10. Failures and the time limit

**Decision**: every Evaluate request is isolated: an exception (access denied, throttling after botocore's standard
retries, validation, unknown evaluator) or a result with `errorCode` becomes that case's "not scored" reason; at most
10 targets go in one request, more targets go in further requests. The AgentCore part has a 10-minute limit: requests
not finished by then are reported as "not scored: time limit". Eight requests run at a time with a 120-second read
timeout. The AgentCore rows are informational (`(info)` in their names), so they never change a bar, the run's pass or
fail, or the gate (FR-003).

**Rationale**: FR-009 and SC-003. The limit is a constant: the slowest piece is one read timeout past it.

**Alternatives**: no limit (a throttled account would stall a QA run for an hour); per-request timeouts only (still
unbounded in total).
