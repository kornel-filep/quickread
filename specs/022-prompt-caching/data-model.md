# Data Model: Prompt caching for the agents

## Token usage (extends specs/014-eval-gate-redteam and specs/017-pr-agent-stacks)

Per model id, four counts:

| field | meaning | Bedrock source | Anthropic source |
|---|---|---|---|
| `in` | input tokens billed at the full input price | `usage.inputTokens` | `usage.input_tokens` |
| `cache_read` | input tokens read from the cache | `usage.cacheReadInputTokens` | `usage.cache_read_input_tokens` |
| `cache_write` | input tokens written to the cache | `usage.cacheWriteInputTokens` | `usage.cache_creation_input_tokens` |
| `out` | output tokens (Claude: thinking included) | `usage.outputTokens` | `usage.output_tokens` |

- All input tokens = `in + cache_read + cache_write`.
- `metering.Metered.tokens`: `{model: [in, out, cache_read, cache_write]}`. `add()` also takes the old two-count
  lists `[in, out]`; `add_usage()` reads a usage dict without the cache keys as zeros (an older stack's answer).
- `Metered.usage()`: `{"tokens": {model: {"in", "out", "cache_read", "cache_write"}}, "guardrail_units": {...},
  "cost_usd": float}` (cost rounded to 4 decimals, as today).
- Estimated cost = sum over models of `in × input + out × output + cache_read × cache read + cache_write × cache write`
  (USD per million tokens, research R5) + guardrail units × their price. A cache price not on record is the input
  price; a model not on record costs 0, as today.

## Prompt caching setting

| where | field | values |
|---|---|---|
| process environment | `PROMPT_CACHE` | `off` turns caching off; unset or any other value: on |
| `quickread.agents` | `CACHE` | bool, read once at import |
| QA run request (`POST /api/runs`) | `prompt_cache` | optional bool, default `true`; any other type is refused |
| CodeBuild build environment | `PROMPT_CACHE` | `on` or `off`, set by the QA Lambda for every run it starts |
| QA run view | `prompt_cache` | `true` (`on`), `false` (`off`), `null` (the build has no `PROMPT_CACHE`: before this feature) |
| live eval report | `prompt_cache` | bool, `agents.CACHE` for the run |

Marks apply when `CACHE` is true and the model is a Nova or `claude-` model; they live only in the request built for
one call, never in a stored conversation.

## Run setup (QA dashboard, extends specs/019-prompt-experiments)

Model, judge, guardrail, edited prompts, label, and now prompt caching. The comparison's setup table compares the
`prompt_cache` values as they are: `null` differs from `true`.

## Daily run metrics (extends the `run` record of specs/010-quality-ledger and the daily EMF line)

| key | value |
|---|---|
| `DigestInputTokens`, `PodcastInputTokens` | all input tokens of the agent's runtime answer, summed over its models |
| `DigestCacheReadTokens`, `PodcastCacheReadTokens` | `cache_read` sum |
| `DigestCacheWriteTokens`, `PodcastCacheWriteTokens` | `cache_write` sum |
| `DigestOutputTokens`, `PodcastOutputTokens` | `out` sum |
| `DigestCostUsd`, `PodcastCostUsd` | the answer's `usage.cost_usd` (model tokens and guardrail units the request spent) |

Zeros when the agent was not called (no candidates, podcast skipped), the call failed, or the answer has no usable
`usage`. Reading them can never raise.

## Production measure (QA history, extends specs/016 research R4)

| suite | measure | value per day |
|---|---|---|
| `run` | `Digest agent cost (USD)` | average `DigestCostUsd` of the day's `run` records that have it; no bar |
