# Contract delta: token usage in runtime answers and live reports

Extends `specs/017-pr-agent-stacks` (the runtime's `usage` answer) and `specs/014-eval-gate-redteam/contracts/gate.md`
(the live report's `usage` and rows). Field meanings: [data-model.md](../data-model.md) Token usage.

## Runtime answer (`main.py handle`)

```json
{"...": "the agent's answer",
 "usage": {"tokens": {"eu.amazon.nova-2-lite-v1:0": {"in": 1200, "out": 900, "cache_read": 30000, "cache_write": 8000}},
           "guardrail_units": {"contentPolicyUnits": 40, "contextualGroundingPolicyUnits": 0},
           "cost_usd": 0.0103}}
```

`cache_read` and `cache_write` are new and always present (0 when nothing was cached). A reader treats a missing key
as 0, so a stack built before this change still adds up.

## Live eval report (`evals/live.py --report`)

- New top-level field `"prompt_cache": bool`: whether the agents of this run marked their requests.
- `usage`, `usage.agent`, `usage.runner`: the shape above.
- Rows (all `>= 0`, informational, never gate a run):

| metric | value |
|---|---|
| eval tokens in (info) | all input tokens: full rate + cache read + cache write (unchanged meaning: before caching every input token was full rate) |
| eval cached tokens read (info) | new |
| eval cached tokens written (info) | new |
| eval tokens out (info) | unchanged |
| eval guardrail text units (info) | unchanged |
| eval cost usd (info) | each bucket at its own price (research R5) |

## Environment

`PROMPT_CACHE=off` runs the in-process agents without cache points. With `--stack` it is refused (exit 2): the
deployed runtime caches by default and does not read the runner's environment.
