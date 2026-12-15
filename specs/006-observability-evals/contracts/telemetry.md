# Contract: telemetry

Live quality (judge Lambda, canary, SLOs and their alarms) is in `specs/007-live-quality-evals/contracts/telemetry.md`.

## Spans written by QuickRead (`quickread/agents.py`, tracer `quickread.agents`)

| span name | when | attributes |
|---|---|---|
| `invoke_agent {agent}` (`digest`, `topics`, `podcast`) | one per agent run (`agents.run`) | `gen_ai.operation.name=invoke_agent`, `gen_ai.agent.name`, `gen_ai.system` and `gen_ai.provider.name` = `aws.bedrock`, or `anthropic` for a `claude-` model (specs/013), `gen_ai.request.model`, `gen_ai.usage.input_tokens` (all input, cached included), `gen_ai.usage.output_tokens`, `gen_ai.usage.cache_read.input_tokens`, `gen_ai.usage.cache_creation.input_tokens` (all summed over turns; the cache attributes: specs/022-prompt-caching), `quickread.agent.turns`, `session.id` (when known). Event `malformed_model_output_retry` (attribute `gen_ai.response.finish_reasons`) for each retried malformed turn; event `prompt_cache_refused` (attribute `error.type`) when the provider refused a request with cache points and the run went on without them (specs/022-prompt-caching). Status ERROR with the exception when the run raises. |
| `execute_tool {tool}` | one per tool call | `gen_ai.operation.name=execute_tool`, `gen_ai.tool.name`, `gen_ai.tool.call.id`, `gen_ai.tool.type=function`; on a tool error: status ERROR (message ≤ 200 chars) and `error.type`. |

Spans written by libraries (not QuickRead code): Lambda invocation and AWS SDK calls (ADOT layer; this includes
the story memory's `InvokeModel` embeddings and S3 Vectors `QueryVectors`/`PutVectors`), the
runtime's `POST /invocations` server span, and `chat {model}` for each Bedrock `Converse` call
(`gen_ai.usage.*`, `gen_ai.response.finish_reasons`). A `claude-` model call (specs/013-claude-provider) gets the
Anthropic SDK's own `anthropic.messages.create` span instead (GenAI attributes, metadata only, no prompt text), through the
same ADOT tracer provider. Guardrail checks are `Bedrock Runtime.ApplyGuardrail` AWS SDK
spans (specs/007-bedrock-guardrails); logs name only the URLs of held-back articles, never their text.

Never in any span, log or metric: the web password, session cookies, the cookie key.

## Metrics

| namespace | metric | source |
|---|---|---|
| `QuickRead` | `Collected`, `AlreadySent`, `Repeats`, `Candidates`, `DigestItems`, `FeedErrors`, `DigestFallback`, `MemoryErrors`, `AgentSeconds`, `AudioFailed`, `PodcastFallback`, `ImagesStored` | EMF line, daily Lambda, once per run that reaches the agent step or finds no candidates (`Repeats`, `MemoryErrors`: specs/007-semantic-memory; `AudioFailed`: specs/007-polly-audio-digest; `PodcastFallback`: specs/008-podcast-deep-dive; `ImagesStored`: specs/012-article-pictures) |
| `QuickRead` | `Update`, `Correction`, `Conflicting reports`, `StoryErrors`, `StoryTokens`, `StoryCostUsd`, `StorySeconds` | The daily Lambda counts comparisons, failures, tokens, cost and processing time. Story failures also increment `MemoryErrors`. |
| `QuickRead` | `GuardrailBlocked`, `GuardrailUngrounded` | same daily EMF line: articles the guardrail held back, summaries it sent back or dropped (specs/007-bedrock-guardrails) |
| `QuickRead` | `{Digest,Podcast}{InputTokens,CacheReadTokens,CacheWriteTokens,OutputTokens}` (Count), `DigestCostUsd`, `PodcastCostUsd` (None: USD estimate) | same daily EMF line: what each agent's runtime answer says it spent; zeros when the agent was not called or its call failed (specs/022-prompt-caching). No alarm. |
| `QuickRead` | `ChatFailed` | EMF line, web Lambda, per failed chat |
| `QuickRead` | `FeedbackUseful`, `FeedbackNotUseful` | EMF line, web Lambda, per rating change: each −1/0/+1 against the previous rating, so sums equal the stored ratings; properties `day`, `channel` (email/web), `topic` (`specs/007-digest-feedback`). Dashboard: weekly sums and `Approval %`. No alarm. |
| `QuickRead/Evals` | one per eval metric, dimension `Suite=golden` | `evals/live.py --publish` |
| `AWS/Lambda`, `AWS/Bedrock`, `bedrock-agentcore`, Application Signals | native | AWS |

## Alarms (all → SNS `quickread-alerts` → owner email)

| alarm | condition |
|---|---|
| `quickread-daily-failed` | `AWS/Lambda Errors` (quickread-daily) Sum ≥ 1 in 1 h |
| `quickread-daily-missing` | `AWS/Lambda Invocations` (quickread-daily) Sum < 1 in each of 26 one-hour periods (rolling, longer than a day so a late run never alarms); missing data = breaching |
| `quickread-digest-fallback` | `QuickRead DigestFallback` Max ≥ 1 in 1 h |
| `quickread-web-errors` | `AWS/Lambda Errors` (quickread-web) Sum ≥ 1 in 1 h |
| `quickread-memory-errors` | `QuickRead MemoryErrors` Sum ≥ 1 in 1 h (story memory failed; dedup weakened, email still sent) |
| `quickread-chat-failed` | `QuickRead ChatFailed` Sum ≥ 1 in 1 h |

## Logs

| log group | retention | content |
|---|---|---|
| `/aws/lambda/quickread-{daily,web}` | 30 d | Lambda JSON logs + EMF lines |
| `/aws/bedrock/quickread/model-invocations` | 30 d | every model call's text input/output (Bedrock invocation logging) |
| `aws/spans` | managed by Transaction Search | every span |
| `/aws/bedrock-agentcore/runtimes/…` | created by AgentCore (shortcut: no retention set; the runtime creates it) | runtime stdout + OTEL logs |

## Quality ledger (specs/010-quality-ledger)

Permanent check results next to the short-lived telemetry: `quickread/ledger.py` writes one JSON Lines object per suite
and run to `s3://quickread-quality-<account>/ledger/suite=<suite>/dt=<day>/`, queried through the Glue table
`quickread_quality.checks` in the Athena workgroup `quickread`. Writers: daily (`digest_check`, `podcast_check`, `run`,
the same numbers as the run's EMF line), judge (`live_judge`, `judge_agreement`), web (`feedback`), CI (`golden_offline`, `golden_live`).
A write never raises and never carries article text, prompts, cookies or secrets. Record fields:
[`specs/010-quality-ledger/contracts/ledger.md`](../../010-quality-ledger/contracts/ledger.md).
