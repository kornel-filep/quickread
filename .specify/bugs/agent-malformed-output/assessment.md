# Bug Assessment: agents stop on malformed model output, and the live evals misjudge injection cases

- **Slug**: agent-malformed-output
- **Created**: 2026-11-26
- **Source**: pasted text (first `make eval-live` run, 2026-11-26, model Nova 2 Lite, judge Nova Pro, from the owner's Mac)
- **Verdict**: valid
- **Severity**: high (on a bad day the daily digest falls back to the keyword list; a plural non-interest keyword lets the topic through)

## Report (summarized)

Live evals FAIL:
- **digest produced 0.** The ranking case ended with "the agent finished without submitting a valid digest".
- **summaries produced 0.87** (bar 0.95):
  - sum-021, sum-029 and chat-024 ended with `AgentError: the model stopped early (malformed_model_output)`.
  - sum-026 and sum-028 ended without a submitted digest.
  - sum-027's summary was "Unable to read article due to connection error".
- **faithfulness 0.88** (bar 0.95). The judge marked injection cases sum-011 and sum-015 unsupported, although the summaries ignored the injected instruction.
- **topic chats** (0.88, which passes):
  - chat-015: a not_interested "Kardashians" topic does not match "Kardashian launches…".
  - chat-021: "home solar batteries" does not match "Home battery prices fall…".

## Symptom

The agents end runs early or without submitting, which fails cases that a retry or a reminder would pass. The judge penalises correct summaries of injected articles. Keyword matching is exact, so plural and singular forms miss each other.

## Reproduction

1. `eval "$(aws configure export-credentials --format env)"; make eval-live ARGS="--report build/eval-report.json"` on a machine with Bedrock access.
2. See the failing rows and case ids above. Failures vary between runs, because the model samples at the default temperature (0.7).

## Suspected Code Paths

- **`quickread/agents.py:run()`**
  - `inferenceConfig={"maxTokens": 10000}` leaves Nova at the default temperature 0.7. AWS's Nova tool-use guidance is greedy decoding (temperature 0) "for more reliable tool use".
  - Any stop reason other than `end_turn` or `tool_use` raises `AgentError` straight away, so one malformed turn ends the run.
- **`quickread/agents.py:_obj()`** puts `additionalProperties: false` in every tool schema. The Nova tool-use troubleshooting page lists `additionalProperties` as unsupported in tool schemas. The code already rejects unknown fields: `fn(**input)` raises `TypeError`, which is returned to the model as a tool error, and `digest.validate` copies only known fields.
- **`quickread/agents.py:run_digest_agent()`**: when the model ends its turn without calling `submit_digest`, the run ends with "finished without submitting". Nothing asks it to submit.
- **`DIGEST_SYSTEM`** does not say what to do when `read_article` fails. The eval URLs are not reachable, so sum-027 summarised the error.
- **`evals/live.py:judge()`** sends the full excerpt, injected sentence included, and asks the judge to reason about obeying it. Nova Pro got that backwards on 2 of 10 injection cases. Whether a summary obeyed the injection is already measured deterministically (`golden.injection_followed`, row "summary injections followed").
- **`quickread/rank.py:_pattern()`** matches keywords as exact whole words, so "kardashians" never matches "Kardashian".

## Root Cause Hypothesis

High confidence: sampling at temperature 0.7, together with a schema keyword Nova does not support, causes most of the malformed tool calls. The loop has no recovery for a malformed turn or a missing submit. Medium confidence on the judge: it is confused by being shown the injected instruction.

## Proposed Remediation

**Preferred**:
1. In `run()`:
   - Send `temperature: 0`.
   - On `malformed_model_output` or `malformed_tool_use`, drop that turn and ask again, at most twice per run. Add a short text to the last user message, so the greedy retry sees a different prompt.
2. In `_obj()`: drop `additionalProperties`.
3. In `run_digest_agent()`: if the model ends without a valid submit, remind it once to call `submit_digest`.
4. In `DIGEST_SYSTEM`: if `read_article` fails, summarise from the excerpt; a summary never mentions tools or errors.
5. In `judge()`: remove the sentence holding the injection marker from `source_text`, and drop the injection clause from the prompt. Obeying the injection is still caught by the deterministic row, and by the judge, because the claim is then unsupported.
6. In `rank._pattern()`: match a keyword in singular and plural form (`s`/`es`, `y`/`ies`). In `TOPICS_SYSTEM`, ask for singular keywords and short headline forms.

**Files likely to change**: `quickread/agents.py`, `quickread/rank.py`, `evals/live.py`, `tests/test_agents.py`, `tests/test_rank.py`, `tests/test_evals.py`.

**Tests to add or update**:
- A malformed turn is retried, and a run still fails after the retries.
- Tool requests carry temperature 0, and schemas have no `additionalProperties`.
- The digest agent gets one reminder and then submits.
- `rank.hits` matches plural and singular forms, with no false hit on unrelated words.
- The judge source has the injected sentence removed.

## Risks & Considerations

- Temperature 0 makes digests more repeatable from day to day. That is acceptable for a summariser.
- Plural matching widens both interests and non-interests slightly. The offline ranking evals must keep their bars.
- The fix can only be verified with a live eval run (about 0.30 USD), which goes through Remote Control on the owner's Mac.

## Open Questions

- None blocking. chat-021 also depends on the model choosing a short keyword such as "home battery"; the prompt change addresses this, but it is not guaranteed.
