# Research: Prompt caching for the agents

Sources: the Bedrock prompt caching guide (docs.aws.amazon.com/bedrock/latest/userguide/prompt-caching.html), the
Nova 2 Lite model card, the AWS Price List API for Amazon Bedrock in eu-central-1 (publication 2026-11-29), the
Anthropic prompt caching and pricing reference (claude-api skill, 2026-11-30), and the OpenTelemetry GenAI semantic
conventions. Not probed live yet: the AgentCore spike (`spike/`, removed before the PR) waits for the owner's typed go.

## R1. Where the cache points go

**Decision**: per model call, a cache point after the system prompt and one at the end of each of the last two user
messages. Bedrock processes points in the order tools, system, messages, so the system point covers the tool
definitions too. Each call of the loop has the shape `[..., user A, assistant, user B]`, and the call before it ended
at `user A`: the point on A reads what that call wrote, the point on B writes for the next call. This also holds after
a malformed-output retry (the point before the changed message still matches), after the digest agent's "submit now"
nudge (a second `run` call), and across topic chat requests (the stored session ends where the last request's final
call ended).

**Rationale**: the Bedrock guide documents the look-back to earlier cache entries ("Claude also checks earlier
content-block boundaries", about 20 blocks) for Claude only; for Nova it documents checkpoints and nothing more, so a
call can only be sure to read the cache at a point that sits where an earlier call wrote one. Three points stay under
the limit of four per request. The marks go on copies built for the call; the conversation that `run` appends to and
the topic chat's `SESSIONS` never hold one, so a later request never carries old marks (FR-002, spec US1 scenario 3).

**Alternatives**: one point at the end of the conversation (the Anthropic pattern): fine on Claude, but on Nova every
call would write a new entry and read none of the last one. A point on every user message: passes the limit of four
after two tool rounds. Points chosen from token counts: needs a tokenizer and still guesses the provider's rules.

## R2. Which models get cache points

**Decision**: model ids containing `amazon.nova-` (Bedrock) and `claude-` ids (Anthropic API, specs/013). Every other
id is called exactly as today.

**Rationale**: the Bedrock guide lists Nova Micro, Lite, Pro, Premier and Nova 2 Lite with `system` and `messages`
checkpoints (tools are not listed for Nova, so the tool definitions get no point of their own); the Anthropic API
caches every current Claude model. The QA dashboard's model list (Nova 2 Lite, Nova Pro, Nova Micro, Claude Haiku,
Sonnet and Opus 5.5) is all covered. A Claude id on Bedrock (`eu.anthropic...`) is not used anywhere and stays
unmarked.

**Alternatives**: mark every model and rely on the fallback (R6): would change requests to models that cannot cache.

## R3. Claude: cache points become `cache_control`

**Decision**: `claude.request` turns a `cachePoint` block into `"cache_control": {"type": "ephemeral"}` on the block
before it. A marked system prompt becomes one text block with the marker (the plain string stays when there is no
point). `claude.response` maps `cache_read_input_tokens` and `cache_creation_input_tokens` to the Converse names
`cacheReadInputTokens` and `cacheWriteInputTokens`; `input_tokens` already excludes them, like Bedrock's `inputTokens`.

**Rationale**: one request shape for both providers keeps `agents.run` provider-free, as specs/013 set out. Claude
allows 4 breakpoints and markers on `tool_result` blocks; current Claude 5.x models cache prefixes from 512 tokens and
silently skip shorter ones. Assistant messages carry Claude's own blocks (`anthropic_content`) unchanged; they never
get a point, because points go on user messages only.

**Alternatives**: Anthropic's automatic caching (one top-level `cache_control`): a second way to say the same thing.

## R4. Usage numbers and span attributes

**Decision**: the meter keeps, per model, input billed at the full rate (Bedrock `inputTokens`, Anthropic
`input_tokens`), cache read, cache write and output. "All input tokens" is the sum of the first three. On the
`invoke_agent` span: `gen_ai.usage.input_tokens` = all input tokens, plus `gen_ai.usage.cache_read.input_tokens` and
`gen_ai.usage.cache_creation.input_tokens`.

**Rationale**: Bedrock states that with caching "the `inputTokens` field represents only the non-cached input tokens";
the OpenTelemetry GenAI conventions define `gen_ai.usage.input_tokens` as all input, cached included, with the two
cache attributes as parts of it. Keeping the total in the span and in the "eval tokens in (info)" row keeps old and new
runs comparable: a cached run shows the same input with a share of it read from the cache.

**Alternatives**: report only uncached input: an old run and a cached run would look like the cached one read less.

## R5. Prices

**Decision** (USD per million tokens; input, output, cache read, cache write):

| model (substring) | input | output | cache read | cache write | source |
|---|---|---|---|---|---|
| `nova-2-lite` | 0.429 | 3.597 | 0.10725 | 0.00 | AWS Price List, eu-central-1 (EUC1-Nova2.0Lite-*) |
| `nova-pro` | 1.05 | 4.20 | 0.2625 | not listed: input price | AWS Price List, eu-central-1 (EUC1-NovaPro-*) |
| `nova-micro` | 0.046 | 0.184 | 0.0115 | not listed: input price | AWS Price List, eu-central-1 (EUC1-NovaMicro-*) |
| `claude-haiku-5-5` | 0.10 | 0.50 | 0.01 | 0.125 | Anthropic (0.1x and 1.25x of input, prompts up to 100K) |
| `claude-sonnet-5-5` | 2.00 | 10.00 | 0.10 | 2.50 | Anthropic |
| `claude-opus-5-5` | 4.00 | 20.00 | 0.20 | 5.00 | Anthropic |

A model with no cache price on record is charged its input price for cached tokens, so the estimate never understates
(FR-005). The Nova input and output prices change too: the table had us-east-1 list prices (0.33/2.75 for Nova 2 Lite,
0.80/3.20 for Nova Pro), and QuickRead runs in Frankfurt through the `eu.` profiles, which bill at the source Region's
price. Estimates from this commit on are about 30% higher for the same tokens; the PR says so, because a comparison
with a run from before shows that step.

**Rationale**: the Nova 2 Lite cache read is 25% of its input price and cache writes are free, so every repeated token
read from the cache saves 75%. Claude writes cost 1.25x input and reads 0.05x-0.1x.

**Alternatives**: keep the us-east-1 prices and add us-east-1 cache prices: the same saving in percent, but every
dollar figure in the talk would be 30% low.

## R6. A provider that refuses the marks

**Decision**: if a marked call fails with a validation error (Bedrock `ValidationException`, Anthropic HTTP 400), `run`
logs a warning, adds the span event `prompt_cache_refused`, sends the same call again without marks and keeps caching
off for the rest of that run. Any other error, or a validation error on an unmarked call, raises as today.

**Rationale**: the Bedrock guide says a prefix under the minimum is simply not cached, but says nothing about a cache
point after tool results or a prefix over Nova's 20K-token cache limit; a long digest run (40 candidates and up to 10
article texts) passes 20K. A refused request is not billed, so the fallback costs one round trip at most per run.

**Alternatives**: no fallback (a refusal would cost the day's digest); count tokens before each call to stay under
20K (needs a tokenizer and guesses the limit's behaviour); match the error text (brittle).

## R7. The switch

**Decision**: `PROMPT_CACHE` in the environment, read once by `quickread/agents.py`: `off` turns caching off, anything
else (or unset) leaves it on. The QA run form sends `prompt_cache` (boolean, default true); the QA Lambda passes
`PROMPT_CACHE=on|off` as a build environment override, so `scripts/qa_run.sh` and `evals/live.py` inherit it. The live
report records `prompt_cache`. `evals/live.py --stack` refuses `PROMPT_CACHE=off`, because the deployed runtime runs
with its own default (on), the same way it refuses `--prompts`.

**Rationale**: one knob for every process that runs an agent; no infrastructure change (CodeBuild accepts override
names the project does not declare, as `LABEL` and `PROMPTS_KEY` already do); the runtime and the daily Lambda need
nothing. Older builds carry no `PROMPT_CACHE`, so the run view shows "not recorded" for them (spec US2 scenario 4).

**Alternatives**: a `--no-cache` flag on `evals/live.py` plus a script branch to pass it: two ways to say one thing;
a production toggle: the spec keeps production always on.

## R8. Production cost per digest

**Decision**: the daily Lambda reads `usage` from the digest and podcast agents' runtime answers (main.py has returned
it since specs/017) and adds ten keys to its run metrics: `{Digest,Podcast}{InputTokens, CacheReadTokens,
CacheWriteTokens, OutputTokens, CostUsd}`. They go out on the existing EMF line and into the ledger's `run` record. A
missing answer, a failed call or an odd usage block gives zeros. `PRODUCTION_SQL` adds the measure "Digest agent cost
(USD)": the day's `element_at(metrics, 'DigestCostUsd')` from `run` records that have it.

**Rationale**: no new AWS call, store or permission; the cost is the runtime's own estimate at the same commit's
prices (model tokens plus the guardrail text units the agent spent). `element_at` returns null for older records
(a map subscript would fail in Athena on a missing key), so the chart starts on the first recorded day (US3
scenario 3).

**Alternatives**: Cost Explorer: daily granularity per service, not per run, and a new permission; a CloudWatch query
of the Bedrock metrics: no cost and no split per agent.

## R9. The judge stays uncached

The judge (Nova Pro) makes one call per batch of 10 cases with a different batch each time, so it repeats little
within a run. Leaving it unmarked keeps the judge, which also scores production (specs/007), exactly as it is.

## R10. Nova's implicit caching

The guide says Nova also caches implicitly, but "implicit cache reuse on Amazon Nova models isn't reported in the
cache usage fields and isn't billed as cache reads". An uncached run therefore shows zero cached tokens and pays the
full input price, so the with-and-without comparison measures exactly what the marks change.

## R11. No golden case

Caching changes how input tokens are billed, not what the model receives (the marks are not text) or returns. No case
can fail before and pass after. The PR eval gate (cached, against the baseline from uncached runs) and the QA
comparison of a cached and an uncached run on the same commit are the regression check (FR-011, SC-002).
