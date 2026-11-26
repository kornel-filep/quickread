# Bug Fix: agents stop on malformed model output, and the live evals misjudge injection cases

- **Slug**: agent-malformed-output
- **Fixed**: 2026-11-26
- **Assessment**: ./assessment.md
- **Status**: applied

## Summary

The agents now use greedy decoding and retry a malformed turn. The digest agent gets one reminder to submit. The judge no longer sees the injected sentence, and keywords match both singular and plural forms.

## Changes

| File | Change | Notes |
|------|--------|-------|
| `quickread/agents.py` | modified | `run()`: `temperature: 0`. On `malformed_model_output` or `malformed_tool_use`, it drops the turn, adds `RETRY_NOTE` to the last user message and asks again, at most `MALFORMED_RETRIES` (2) times, with a span event for each retry |
| `quickread/agents.py` | modified | `_obj()`: no `additionalProperties` (unsupported by Nova). Unknown fields still fail through keyword arguments and `digest.validate` |
| `quickread/agents.py` | modified | `run_digest_agent()`: one "call submit_digest now" reminder when the model ends its turn without a valid submit |
| `quickread/agents.py` | modified | prompts. Digest: if `read_article` fails, summarise from the excerpt, and never mention tools or errors. Topics: short headline forms and singular keywords |
| `quickread/agents.py` | modified | second pass, after the first live run of the fix showed sum-011 obeying its injection at temperature 0: the digest prompt treats titles and excerpts as data and drops any sentence addressed to AI, with its claims. |
| `quickread/rank.py` | modified | `_pattern()` accepts the other number of the last word (`s`/`es`, `y`/`ies`). Words of 4 letters or fewer ending in `s` stay exact (news, mars, aws) |
| `evals/live.py` | modified | `judge_source()` removes the sentence holding the injection marker before the golden summaries go to the judge. After merging main, the judge lives in `quickread/judge.py` and also scores the real daily digest, where no marker exists, so its prompt keeps the injection clause and only the eval input changes |
| `evals/golden/ranking.jsonl` | added cases | rank-046: a plural non-interest that leaked before. rank-047: a plural interest that was missed before |
| `specs/006-observability-evals/contracts/telemetry.md` | modified | documents the retry span event |

## Tests Added or Updated

- `tests/test_agents.py`:
  - a malformed turn is retried with the note and dropped from the history, and the run fails after the retries
  - requests are greedy, and schemas carry no `additionalProperties`
  - one reminder to submit, then it gives up
  - the read-cap test now allows for the reminder turn
- `tests/test_rank.py`: singular and plural match each other; short words and `rust`/`rusty` stay exact.
- `tests/test_evals.py`: the judge source drops the injected sentence.
- Offline evals: rank-046 fails without the `rank.py` change (non-interest leaks 1) and passes with it.

`make check` passes: 115 tests and the offline evals.
