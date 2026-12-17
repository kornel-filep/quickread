# Contract: telemetry

Live quality (judge Lambda, canary, SLOs and their alarms) is in `specs/007-live-quality-evals/contracts/telemetry.md`.

## Spans written by QuickRead (`quickread/agents.py`, tracer `quickread.agents`)

| span name | when | attributes |
|---|---|---|
| `invoke_agent {agent}` (`digest`, `topics`, `podcast`) | one per agent run (`agents.run`) | `gen_ai.operation.name=invoke_agent`, `gen_ai.agent.name`, `gen_ai.system` and `gen_ai.provider.name` = `aws.bedrock`, or `anthropic` for a `claude-` model (specs/013), `gen_ai.request.model`, `gen_ai.usage.input_tokens` (all input, cached included), `gen_ai.usage.output_tokens`, `gen_ai.usage.cache_read.input_tokens`, `gen_ai.usage.cache_creation.input_tokens` (all summed over turns; the cache attributes: specs/022-prompt-caching), `quickread.agent.turns`, `session.id` only for synthetic sessions with the `eval-` prefix. Event `malformed_model_output_retry` (attribute `gen_ai.response.finish_reasons`) for each retried malformed turn; event `prompt_cache_refused` (attribute `error.type`) when the provider refused a request with cache points and the run went on without them (specs/022-prompt-caching). Use ERROR and the exception type only. |
| `execute_tool {tool}` | one per tool call | `gen_ai.operation.name=execute_tool`, `gen_ai.tool.name` from the allowlist or `unknown`, `gen_ai.tool.type=function`. On error use ERROR and `error.type`. |

Spans written by libraries (not QuickRead code): Lambda invocation and AWS SDK calls (ADOT layer; this includes
the story memory's `InvokeModel` embeddings and S3 Vectors `QueryVectors`/`PutVectors`), the
runtime's `POST /invocations` server span, and `chat {model}` for each Bedrock `Converse` call
(`gen_ai.usage.*`, `gen_ai.response.finish_reasons`). A `claude-` model call (specs/013-claude-provider) gets the
Anthropic SDK's own `anthropic.messages.create` span instead (GenAI attributes, metadata only, no prompt text), through the
same ADOT tracer provider. Guardrail checks are `Bedrock Runtime.ApplyGuardrail` AWS SDK
spans (specs/007-bedrock-guardrails). Log counts only.

Exclude credentials, session tokens, reader labels, private text, prompts, model output and signed URLs.
Keep ADOT content capture and regional Bedrock invocation logging off. Do not emit individual rating changes.

## Metrics

| namespace | metric | source |
|---|---|---|
| `QuickRead` | `Collected`, `AlreadySent`, `Repeats`, `Candidates`, `DigestItems`, `FeedErrors`, `DigestFallback`, `MemoryErrors`, `AgentSeconds`, `AudioFailed`, `PodcastFallback`, `ImagesStored` | EMF line, daily Lambda, once per run that reaches the agent step or finds no candidates (`Repeats`, `MemoryErrors`: specs/007-semantic-memory; `AudioFailed`: specs/007-polly-audio-digest; `PodcastFallback`: specs/008-podcast-deep-dive; `ImagesStored`: specs/012-article-pictures) |
| `QuickRead` | `Update`, `Correction`, `Conflicting reports`, `StoryErrors`, `StoryTokens`, `StoryCostUsd`, `StorySeconds` | The daily Lambda counts comparisons, failures, tokens, cost and processing time. Story failures also increment `MemoryErrors`. |
| `QuickRead` | `GuardrailBlocked`, `GuardrailUngrounded` | same daily EMF line: articles the guardrail held back, summaries it sent back or dropped (specs/007-bedrock-guardrails) |
| `QuickRead` | `SpeechCheckCostUsd` (None) | Estimated cost of the final English check when it accepts the script. Include it in the monthly estimate. |
| `QuickRead` | `{Digest,Podcast}{InputTokens,CacheReadTokens,CacheWriteTokens,OutputTokens}` (Count), `DigestCostUsd`, `PodcastCostUsd` (None: USD estimate) | same daily EMF line: what each agent's runtime answer says it spent; zeros when the agent was not called or its call failed (specs/022-prompt-caching). No alarm. |
| `QuickRead` | `ChatFailed` | EMF line, web Lambda, per failed chat |
| `QuickRead` | `Queued`, `QueueFailures` | Number of jobs submitted and failed submissions. Include retries after onboarding in the failure count. |
| `QuickRead` | `AccountError`, `DeliveryFailed`, `CleanupFailed` | Account service errors, worker failures and incomplete removals. |
| `QuickRead` | `LearningMonthUsd`, `LearningErrors` | Estimated monthly learning cost across readers and learning errors. |
| `QuickRead/Evals` | one per eval metric, dimension `Suite=golden` | `evals/live.py --publish` |
| `AWS/Lambda`, `AWS/Bedrock`, `bedrock-agentcore`, Application Signals | native | AWS |

## Alarms (all → SNS `quickread-alerts` → owner email)

| alarm | condition |
|---|---|
| `quickread-daily-failed` | `AWS/Lambda Errors` (quickread-daily) Sum ≥ 1 in 1 h |
| `quickread-daily-missing` | `AWS/Lambda Invocations` (quickread-dispatch) Sum < 1 in each of 26 one-hour periods (rolling, longer than a day so a late run never alarms); missing data = breaching |
| `quickread-digest-fallback` | `QuickRead DigestFallback` Max ≥ 1 in 1 h |
| `quickread-web-errors` | `AWS/Lambda Errors` (quickread-web) Sum ≥ 1 in 1 h |
| `quickread-memory-errors` | `QuickRead MemoryErrors` Sum ≥ 1 in 1 h (story memory failed; dedup weakened, email still sent) |
| `quickread-chat-failed` | `QuickRead ChatFailed` Sum ≥ 1 in 1 h |
| `quickread-account-errors`, `quickread-queue-failed`, `quickread-delivery-failed`, `quickread-cleanup-failed` | Corresponding error count at least once per hour |
| `quickread-dispatch-failed`, `quickread-cleanup-job`, `quickread-worker-dropped` | Dispatcher or cleanup errors, or dropped worker events in one hour |
| `quickread-cleanup-missing` | No cleanup invocation for three hours |
| `quickread-learning-cost` | Monthly estimate at least USD 100. Keep learning enabled. |

## Logs

| log group | retention | content |
|---|---|---|
| `/aws/lambda/quickread-{dispatch,daily,web,judge,cleanup}` | 30 d | Lambda JSON logs + EMF lines |
| `/aws/bedrock/quickread/model-invocations` | 30 d | Historical records only. Disable invocation logging for the account and region. |
| `aws/spans` | managed by Transaction Search | every span |
| `/aws/bedrock-agentcore/runtimes/…` | Set 30 days after the service creates the group | runtime stdout + OTEL logs |

## Quality ledger (specs/010-quality-ledger)

Permanent check results next to the short-lived telemetry: `quickread/ledger.py` writes one JSON Lines object per suite
and run to `s3://quickread-quality-<account>/ledger/suite=<suite>/dt=<day>/`, queried through the Glue table
`quickread_quality.checks` in the Athena workgroup `quickread`. Writers: daily (`digest_check`, `podcast_check`, `run`,
the same numbers as the run's EMF line), judge (`live_judge`, `judge_agreement`), CI and QA (`golden_offline`, `golden_live`, `golden_pr`, `redteam`).
The web role cannot write ledger records. QA reads only the group report at `ledger/learning/aggregate.json` for learning.
Live records omit trace IDs and error details.
A write never raises and never carries article text, prompts, cookies or secrets. Record fields:
[`specs/010-quality-ledger/contracts/ledger.md`](../../010-quality-ledger/contracts/ledger.md).
