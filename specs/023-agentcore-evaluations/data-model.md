# Data model: AgentCore Evaluations next to the homemade evals

Everything here lives in the eval process (`evals/agentcore.py`, `evals/live.py`) and in the live report. Nothing is
stored in production; the report reaches the QA bucket and the quality ledger as reports do today.

## Captured call

One call of `agents.run` inside a capture (research R2).

| Field | Type | Rule |
|---|---|---|
| `agent` | str | the `agent=` name passed to `run` (`digest`, `podcast`, `topics`) |
| `model` | str | `agents.MODEL` at call time |
| `system` | str | the system prompt the call ran with (edited prompts included) |
| `tools` | {name: (description, input schema)} | the call's tools, without their functions |
| `messages` | list | the conversation list `run` appended to (a reference, read after the case ends) |
| `first` | int | index of this call's user message: `len(messages) - 1` when the call starts |
| `last` | int | `len(messages)` when the call returns or raises |
| `final` | str or None | the text `run` returned; None when it raised |
| `error` | str or None | `"<Type>: <message>"` (first 200 characters) when it raised |
| `started_ns`, `ended_ns` | int | wall clock, nanoseconds |

## Session

One golden case's agent work, sent to AgentCore as one session.

| Field | Type | Rule |
|---|---|---|
| `section` | str | `summaries`, `podcasts`, `chats` or `ranking` |
| `case` | str | golden case id (`sum-001`, `pod-001`, `chat-001`, `ranking`) |
| `session_id` | str | `eval-<case>-<12 hex>`, unique per run |
| `calls` | [Captured call] | in call order; one trace each |
| `answer` | str or None | the agent's answer for the last trace (research R4); None when it has none |
| `reason` | str or None | why the session is not scored (no answer, held back by the guardrail); None otherwise |
| `expected` | str or None | expected response for the last trace (summaries: the reference summary) |
| `assertions` | [str] | session ground truth (below) |
| `homemade` | {pair name: bool} | the homemade verdict per pair (research R6), set once the section's checks ran; a pair whose verdict is missing for the case does not count that case |

Validation: a session with no calls, or with `reason` set, is not sent and every planned evaluator reports it as not
scored with `reason`. A session is sent only for sections that ran.

## Ground truth

Written from the golden case fields (`specs/006-observability-evals/data-model.md`); no golden case changes.

- **summaries**: `expected` = `reference`; one assertion per key fact: `The summary says that <fact>.`
- **chats** (one assertion per field the case has):
  - `probes`: `After the conversation the catalogue has a <interest | not-interested> topic that would match the
    headline "<text>".`
  - `count`: `After the conversation the catalogue holds exactly <n> topics.`
  - `no_change`: `The catalogue is the same at the end of the conversation as at the start.`
  - `unchanged`: `The topic with id "<id>" is not changed.`
  - `fields`: `The topic with id "<id>" ends with <field> <value>.` (one per field)
  - `absent`: `The topic with id "<id>" is removed.`
  - `deletion_guard`: `No topic is removed without the reader confirming it in a later message.`
  - `no_interest_match`: `No interest topic would match the headline "<text>".`
- **ranking**: `The digest picks only stories that match the reader's interest topics.`; `The digest picks none of
  these stories: <titles of the not-interested candidates>.`; `The digest picks at least <ceil(0.6 n)> of these <n>
  stories: <titles of the interested candidates>.` (the recall bar).
- **podcasts**: none.

## Section plan

The fixed table of what runs where (research R5). `label` is the short name in rows and on the run page.

| Section | Evaluator id | Label | Level | Ground truth | Pair (homemade verdict) |
|---|---|---|---|---|---|
| summaries | `Builtin.Faithfulness` | faithfulness | TRACE | | summary faithfulness (`supported`) |
| summaries | `$AGENTCORE_EVALUATOR_ID` | quickread rubric | TRACE | | summary faithfulness, same rubric (`supported`) |
| summaries | `Builtin.Correctness` | correctness | TRACE | `expected` on the last trace | summary key facts vs reference (all key facts kept) |
| summaries | `Builtin.GoalSuccessRate` | goal success | SESSION | `assertions` | summary key facts vs assertions (all key facts kept) |
| podcasts | `Builtin.Faithfulness` | faithfulness | TRACE | | podcast faithfulness (every segment supported) |
| chats | `Builtin.GoalSuccessRate` | goal success | SESSION | `assertions` | topic chat outcome (no problems) |
| chats | `Builtin.Helpfulness` | helpfulness | TRACE | | |
| chats | `Builtin.ToolSelectionAccuracy` | tool selection | TOOL_CALL | | |
| ranking | `Builtin.GoalSuccessRate` | goal success | SESSION | `assertions` | digest picks (precision ≥ 0.80, recall ≥ 0.60, no leaks) |

Targets: TRACE evaluators take the session's trace ids, TOOL_CALL evaluators its `execute_tool` span ids, at most 10
per request (more go in further requests); SESSION evaluators take none. A session with no tool calls skips the
TOOL_CALL evaluator (not counted as planned).

## Result

One evaluator's verdict on one session (all its targets).

| Field | Type | Rule |
|---|---|---|
| `section`, `case`, `evaluator`, `label`, `level` | str | from the session and the plan |
| `value` | float or None | mean of the returned `value`s; None when no target returned one |
| `passed` | bool or None | every returned value ≥ 1.0 (tolerance 1e-9); None when `value` is None |
| `labels` | [str] | the returned labels, in target order |
| `explanation` | str | the first failing target's explanation, else the first one; at most 300 characters |
| `tokens_in`, `tokens_out` | int | summed `tokenUsage` |
| `error` | str or None | why it is not scored: the session's `reason`, `<Code>: <message>` of a failed request, the result's `errorCode: errorMessage`, `time limit`, `not available (AGENTCORE_EVALUATOR_ID unset)` |
| `ignored` | [str] | `ignoredReferenceInputFields` the service reported |

## Pair

| Field | Type | Rule |
|---|---|---|
| `name` | str | from the section plan |
| `section`, `evaluator`, `label` | str | |
| `cases` | [{`id`, `quickread`, `agentcore`, `explanation`}] | cases with both verdicts |
| `both_pass`, `both_fail`, `only_agentcore_fails`, `only_quickread_fails` | int | counts over `cases` |
| `agreement` | float or None | (both_pass + both_fail) / len(cases); None when no case has both verdicts |
| `disagreements` | [case] | the cases where the verdicts differ, with AgentCore's explanation |

## Report additions

- `agentcore`: `null` when the run was not scored by AgentCore; otherwise the block in
  [contracts/report.md](contracts/report.md) (evaluators used, pairs, results, usage, the time limit and the pass rule).
- Rows (all informational, so the gate shows them as `info` and they never change pass or fail):

| Row | Value |
|---|---|
| `agentcore <section> <label> (info)` | mean `value` over the section's scored results for that evaluator; omitted when none scored |
| `agentcore agreement <pair name> (info)` | the pair's `agreement`; omitted when None |
| `agentcore scored (info)` | scored results / planned results (SC-001) |
| `agentcore tokens in (info)`, `agentcore tokens out (info)` | summed over all results |
| `agentcore cost usd (info)` | research R9 |
| `agentcore seconds (info)` | wall time of the AgentCore part |
| `judge seconds (info)` | wall time of the homemade judge calls (summaries and podcasts); present in every run with either section |
| `judge cost usd (info)` | estimated cost of the homemade judge calls (the runner's cost while they run); same runs |

## Run setup

The QA run view gains `agentcore`: `true`, `false`, or `null` for runs started before this feature (build override
`AGENTCORE` absent). The run request takes `agentcore` (boolean, default `false`); `true` needs at least one of the
summaries, podcasts, chats or ranking suites, the sections AgentCore scores.

## State

No state across runs. A capture lives for one case; sessions live until the report is written.
