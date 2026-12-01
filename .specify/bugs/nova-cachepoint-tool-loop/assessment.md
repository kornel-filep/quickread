# Bug Assessment: Nova 2 Lite refuses cache points in tool loops

- **Slug**: nova-cachepoint-tool-loop
- **Created**: 2026-12-01
- **Source**: pasted text (live findings of 2026-11-30: QA run `quickread-qa-evals:971983ac-a10e-42f1-b6a5-cca1d5dc8b6e`
  and the AgentCore spike run on the owner's Mac, report kept outside the repository)
- **Verdict**: valid
- **Severity**: medium

## Report (verbatim or summarized)

Converse with `eu.amazon.nova-2-lite-v1:0` returns `ValidationException`:
"Malformed input request: #/messages/2/content/5: extraneous key [cachePoint] is not permitted, please reformat your
input and try again." when `agents.cached()` appends a `cachePoint` block to a user message that carries `toolResult`
blocks. The spike also saw the same refusal for a cache point in `toolConfig.tools` (`#/toolConfig/tools/1`) and inside
`toolResult` content (`#/messages/2/content/0`), and a `ModelErrorException` for five cache points. A cache point after
the system prompt and after a text-only first user message works: 10,688 tokens written on the first call and read on
the second. In the QA run every agent's tool loop logged "the model refused the cache points" and ran on uncached.

## Symptom

Every multi-turn agent run on Nova (the digest agent after `read_article`, the podcast agent, topic chats with tool
calls) sends one request that Bedrock refuses, then turns caching off for the rest of that run, so only its first call
is ever cached. Expected: every call of the loop reads the cached system prompt and brief.

## Reproduction

1. `PROMPT_CACHE` on (the default), model Nova 2 Lite.
2. Run any agent whose model calls a tool, e.g. `run_digest_agent` with a candidate it reads.
3. Call 2 carries `[brief, assistant toolUse, user toolResult + cachePoint]`; Bedrock refuses it with the message above.
4. `run` logs the warning, adds the span event `prompt_cache_refused`, sends the call again unmarked and keeps caching
   off (specs/022 research R6), so calls 2..n read nothing from the cache.

## Suspected Code Paths

- `quickread/agents.py:cached()` — marks "the last two user messages", which in a tool loop are tool-result messages.
- `quickread/agents.py:run()` — the research R6 fallback that hides the refusal (it works as designed: the run goes on).
- `tests/test_agents.py:test_cache_points_mark_the_system_prompt_and_the_last_two_user_messages` — asserts the marks on
  the tool-result messages (`marked(last) == [2, 4]`) with the default (Nova) model, so it locks the refused shape in.

## Root Cause Hypothesis

specs/022 research R1 assumed a cache point may end any user message; the Bedrock guide does not say that Nova refuses
one in a message with tool results, and the fakes in the tests accept any shape. Nova accepts cache points in `system`
and in text-only user messages. Confidence: high (the error names the exact path, and the system + first-message shape
cached and read 10,688 tokens in the same session).

## Proposed Remediation

**Preferred**: on Nova, `cached()` marks only user messages without `toolResult` blocks (the last two of those), next to
the system point. In a tool loop that is the brief, so every call reads the system prompt and brief from the cache and
the growing tail of tool results is sent uncached; topic chats keep their two marks on the reader's own messages.
Claude on the Anthropic API takes `cache_control` on tool results, so its marks stay as they are.

**Alternatives**:
- Turn message marks off on Nova and keep only the system point: simpler, but the system prompt alone (about 450
  tokens) is likely below Nova's minimum checkpoint size, so little or nothing would be cached.
- Put the point on the last assistant message instead: untested on Nova; the error class suggests the same refusal.

**Files likely to change**:
- `quickread/agents.py`
- `tests/test_agents.py`

**Tests to add or update**:
- On Nova, `cached()` leaves tool-result messages unmarked and marks the brief; on Claude the last two user messages
  stay marked (unit test of `cached()`).
- The loop test: on the default model the last request's only message mark is the brief, and no request marks a
  message that holds a `toolResult`.

## Risks & Considerations

- Less is cached than specs/022 planned (no tool-result tails), but more than today (today the fallback leaves calls
  2..n uncached). The brief dominates the input (40 candidates, about 10K tokens).
- No golden case can show it: caching changes billing, not what the model receives (specs/022 research R11). The live
  check is the QA run's log: no "refused the cache points" warning and cached reads on every call of a loop.
- The research R6 fallback stays for anything else a provider refuses.

## Open Questions

- None blocking.
