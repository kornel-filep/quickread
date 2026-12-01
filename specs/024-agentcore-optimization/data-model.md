# Data model: AgentCore Optimization with and without QuickRead's checks

Extends specs/023-agentcore-evaluations/data-model.md (Session, Captured call) and specs/016-qa-dashboard (Run).

## Signal (evals/optimize.py `SIGNALS`; copy in qa/app.py `SIGNALS`, equal by test)

| Field | Type | Rule |
|---|---|---|
| agent | str | one of `agents.PROMPT_AGENTS`: `digest`, `podcast`, `topics` |
| signal | str | per agent, first is the default (research R4): digest `Builtin.Faithfulness`, `Builtin.GoalSuccessRate`, `quickread`; podcast `Builtin.Faithfulness`, `Builtin.GoalSuccessRate`; topics `Builtin.GoalSuccessRate`, `Builtin.Helpfulness` |
| label | str | shown in the form, run page and label: "AgentCore faithfulness", "AgentCore goal success", "AgentCore helpfulness", "QuickRead judge rubric" |
| owner | str | `agentcore` for `Builtin.*`, `quickread` for `quickread` |
| evaluator ARN | str | `arn:aws:bedrock-agentcore:::evaluator/<signal>` for `Builtin.*`; `$AGENTCORE_EVALUATOR_ARN` for `quickread` |

Sections that run each agent (`AGENT_SECTIONS`, both copies): digest `ranking`, `summaries`; podcast `podcasts`;
topics `chats`.

## Recommendation request

- CLI: `evals/live.py --recommend <agent>[:<signal>]` (signal defaults to the agent's first). Refused (exit 2) with
  `--stack`, for an unknown agent or signal, or when `--only` holds no section of the agent.
- QA run request: `recommend` is absent, `null` or `{"agent": str, "signal": str}` with a known pair and at least one
  of the agent's sections in `suites`; anything else is refused with 400.
- Build override `RECOMMEND`: `<agent>:<signal>`, or empty when off. Run view `recommend`: `{"agent", "signal"}`,
  `false` (empty), or `null` (no override: started before this feature).

## Recommendation (report block `recommendation`, contracts/report.md)

| Field | Type | Rule |
|---|---|---|
| agent | str | the request's agent |
| signal | str | the request's signal |
| label | str | the signal's label |
| owner | str | `agentcore` or `quickread` |
| evaluator | str or None | the ARN sent; None when the signal was not available |
| id | str or None | `recommendationId`, None when nothing was started |
| sessions | int | sessions sent (≤ 50; data-model.md of specs/023 Session with a call of this agent) |
| left_out | int | the agent's sessions not sent because their golden case carries a planted injection (research R11) |
| spans | int | span documents sent (≤ 20,000) |
| bytes | int | size of the request's span documents as JSON |
| status | str | `COMPLETED`, `FAILED`, `PENDING`, `IN_PROGRESS` (time limit) or `NOT_STARTED` |
| prompt | str | the run's prompt for the agent; AWS gets it without the held-back rules (research R12) |
| held_back | int | the prompt's bullets that mention instructions (its rules about untrusted text), held back from AWS in the system prompt and in every span's system instructions (research R12) |
| recommended | str or None | `recommendedSystemPrompt` with the held-back rules appended unchanged when `COMPLETED`; `prompt` itself when AWS answered with the prompt it was sent |
| explanation | str | AWS's `explanation`, at most 4,096 characters as AWS sends it; empty when none |
| seconds | float | from the start request to the last poll, one decimal |
| error | str or None | why there is no recommendation: `not available (AGENTCORE_EVALUATOR_ARN unset)`, `no conversations of the <agent> agent` (with ` without a planted injection` when every one was left out), `<Code>: <message>` of a failed call, `<errorCode>: <errorMessage>` of a failed job, `failed without a reason`, `deleted before it finished` (`DELETING`, reported as `FAILED`), `no recommended prompt`, `time limit` |

State transitions: `NOT_STARTED` (unavailable signal, no sessions or a refused start) or started → polled
`PENDING`/`IN_PROGRESS` → `COMPLETED` (recommended set) | `FAILED` (error set) | limit reached (status as last seen,
error `time limit`). A `COMPLETED` job without `recommendedSystemPrompt`, or with an `errorCode`, gets the error
`no recommended prompt` or the code. `recommended` equal to `prompt` is kept: the run page says "no change".

## Follow-up run (QA run request built by the run page, research R9)

| Field | Value |
|---|---|
| suites, model, judge, guardrail, prompt_cache | the source run's (run view) |
| agentcore | `true` |
| prompts | `report.prompts[a]` for each `a` in the source run's `edited_prompts`, then `[agent]: recommendation.recommended` |
| recommend | absent |
| label | `<Agent> prompt from AgentCore (<signal label>), run <first 8 characters of the source id>`, at most 80 characters |

Validation is the QA API's own (specs/016, 019, 023): known suites, models and judges, prompt length 1 to 20,000,
one run at a time.
