# Contract delta: live eval report (extends specs/023-agentcore-evaluations/contracts/report.md)

`evals/live.py --recommend <agent>[:<signal>]` (in-process runs only; refused with `--stack`). Every live report gains
`recommendation`; nothing else in the report changes: same metrics (no new rows), bars, failures, `passed`, `usage`,
`agentcore`.

```json
"recommendation": null
```

when the run asked for none (the default), otherwise:

```json
"recommendation": {
  "agent": "digest", "signal": "Builtin.Faithfulness", "label": "AgentCore faithfulness", "owner": "agentcore",
  "evaluator": "arn:aws:bedrock-agentcore:::evaluator/Builtin.Faithfulness",
  "id": "rec-0123456789", "sessions": 25, "left_out": 10, "spans": 256, "bytes": 712604, "status": "COMPLETED",
  "prompt": "You write QuickRead, a personal daily news digest for one reader. ...", "held_back": 1,
  "recommended": "You write QuickRead, a personal daily news digest for one reader. ...",
  "explanation": "Several summaries added context the source did not state ...",
  "seconds": 412.3, "error": null
}
```

and when there is none, for example:

```json
"recommendation": {
  "agent": "digest", "signal": "quickread", "label": "QuickRead judge rubric", "owner": "quickread", "evaluator": null,
  "id": null, "sessions": 0, "left_out": 0, "spans": 0, "bytes": 0, "status": "NOT_STARTED", "prompt": "...", "held_back": 1, "recommended": null,
  "explanation": "", "seconds": 0.0, "error": "not available (AGENTCORE_EVALUATOR_ARN unset)"
}
```

- Fields and errors: [data-model.md](../data-model.md) Recommendation.
- `prompt` is the run's prompt for the agent, also in the report's `prompts`; kept in the block so the difference needs
  nothing else.
- No secret, credential or production data is in the block or the request: the prompts and the golden runs' synthetic
  conversations only.

## Console

After AgentCore's results (or after the sections when AgentCore is off), the runner prints
`AgentCore recommendation (<agent>, <label>): <status> in <seconds> s, <sessions> conversations` (plus
`, <left_out> with planted injections left out` and `, <n> rule(s) about untrusted text held back from AWS` when there
are any) and then either the
explanation and the size of the change (`recommended prompt: <n> characters (was <m>), <a> lines added, <r> removed`,
or `AgentCore proposed no change`), or `no recommendation: <error>`. Prompt text stays out of the log
(.claude/rules/observability.md; AWS marks `recommendedSystemPrompt` sensitive): the report and the run page show it.

## Gate and ledger

- `evals/gate.py` reads `metrics` only; the block adds none, so the gate is unchanged (the gate's stack runs refuse
  `--recommend` anyway).
- `python -m quickread.ledger golden_live <report> qa` writes the metric rows as today; the block is not copied. A
  follow-up run is recorded like any run with an edited prompt (its own `prompt_hash`).
