# Contract delta: telemetry (extends specs/006-observability-evals/contracts/telemetry.md)

## Span `invoke_agent {agent}`

| attribute / event | change |
|---|---|
| `gen_ai.usage.input_tokens` | all input tokens over the run's turns, cached ones included (the GenAI conventions' definition; equal to the old value when nothing is cached) |
| `gen_ai.usage.cache_read.input_tokens` | new: input tokens read from the cache, summed over turns |
| `gen_ai.usage.cache_creation.input_tokens` | new: input tokens written to the cache, summed over turns |
| event `prompt_cache_refused` | new, attribute `error.type`: the provider refused a marked request; the run continues unmarked |

No prompt text, mark or token content is added to spans or logs.

## Metrics (namespace `QuickRead`, daily Lambda's EMF line, once per run that reaches the agent step)

| metric | unit |
|---|---|
| `DigestInputTokens`, `DigestCacheReadTokens`, `DigestCacheWriteTokens`, `DigestOutputTokens` | Count |
| `PodcastInputTokens`, `PodcastCacheReadTokens`, `PodcastCacheWriteTokens`, `PodcastOutputTokens` | Count |
| `DigestCostUsd`, `PodcastCostUsd` | None (USD estimate) |

The same keys land in the quality ledger's `run` record (`metrics`). No alarm.

## Configuration

`PROMPT_CACHE` (environment): `off` turns the cache points off for that process. Unset in production (on).
