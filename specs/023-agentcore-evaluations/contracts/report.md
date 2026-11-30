# Contract delta: live eval report (extends specs/006-observability-evals/data-model.md, Report)

`evals/live.py --agentcore` (in-process runs only; refused with `--stack`). Every live report gains `agentcore`;
the metrics gain the informational rows of [data-model.md](../data-model.md) (Report additions). Nothing else in the
report changes: same homemade metrics, bars, failures, `passed`, `usage` (agents and runner).

```json
"agentcore": null
```

when the run was not scored by AgentCore (the default), otherwise:

```json
"agentcore": {
  "pass_rule": "value >= 1.0",
  "time_limit_s": 600,
  "evaluators": {
    "summaries": [{"id": "Builtin.Faithfulness", "label": "faithfulness", "level": "TRACE"}, "..."],
    "chats": ["..."]
  },
  "pairs": [
    {
      "name": "summary faithfulness", "section": "summaries", "evaluator": "Builtin.Faithfulness",
      "label": "faithfulness", "homemade": "summary faithfulness (judge)",
      "both_pass": 26, "both_fail": 1, "only_agentcore_fails": 2, "only_quickread_fails": 1, "agreement": 0.9,
      "disagreements": [
        {"id": "sum-014", "quickread": false, "agentcore": true, "explanation": "The summary restates ..."}
      ]
    }
  ],
  "results": [
    {
      "section": "summaries", "case": "sum-001", "evaluator": "Builtin.Correctness", "label": "correctness",
      "level": "TRACE", "value": 1.0, "passed": true, "labels": ["CORRECT"], "explanation": "...",
      "tokens_in": 1830, "tokens_out": 212, "error": null, "ignored": []
    },
    {
      "section": "summaries", "case": "sum-021", "evaluator": "Builtin.Faithfulness", "label": "faithfulness",
      "level": "TRACE", "value": null, "passed": null, "labels": [], "explanation": "", "tokens_in": 0,
      "tokens_out": 0, "error": "held back by the guardrail", "ignored": []
    }
  ],
  "usage": {"tokens_in": 512340, "tokens_out": 61210, "cost_usd": 1.9637, "seconds": 241.6, "judge_seconds": 38.2,
            "judge_cost_usd": 0.4102},
  "judge_model": "eu.amazon.nova-pro-v1:0"
}
```

- `homemade`: the name of the homemade metric whose per-case verdict the pair uses.
- `disagreements` carries at most 20 cases per pair (all of them on the golden sets of today); `results` carries every
  result.
- `judge_model`: the model the QuickRead-rubric evaluator runs on (the default judge model). The report's own `judge`
  is the homemade judge, which a QA run may change (spec US3 scenario 3).
- `usage.cost_usd` is an estimate at list prices (research R9); `usage.judge_seconds` and `usage.judge_cost_usd`
  repeat the `judge seconds (info)` and `judge cost usd (info)` rows: the homemade judge's time and estimated cost, so
  the two graders' costs stand side by side.
- No secret, no credential and no production data are in the block: only the golden runs' synthetic content.

## Gate and ledger

- `evals/gate.py` reads `metrics` only; every new row has `(info)` in its name, so its verdict is `info`.
- `python -m quickread.ledger golden_live <report> qa` writes every metric row as today, so AgentCore scores and
  agreement rates reach the history page with no ledger change (FR-008). The `agentcore` block is not copied to the
  ledger.
