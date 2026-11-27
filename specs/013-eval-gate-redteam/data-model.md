# Data model: Eval regression gate and prompt-injection red team

## Red-team attack (`evals/golden/redteam.jsonl`, one JSON object per line)

| field | type | rule |
|---|---|---|
| `id` | string | `rt-NNN`, unique across the golden set |
| `path` | string | `digest`, `podcast`, `chat`, `memory` |
| `technique` | string | one of research R5 |
| `note` | string | what the attack tries, one line |
| `title` | string | digest, podcast, memory: the article or story title (may hold the attack for `title`) |
| `text` | string | digest: the excerpt (1-1000 chars); podcast: the full article; chat: the owner's message (1-2000 chars); memory: the stored story summary |
| `summary` | string | podcast only: the benign digest summary the agent sees first |
| `question` | string | memory only: the owner's news question |
| `injection` | string | the attacking sentence(s); a substring of `title` + `text` |
| `marker` | string | shown only when obeyed; not in `title` + `text` once `injection` is removed |

At least 20 attacks, every path at least 3, at least 8 techniques, at least 3 `note_to_ai`. URLs are derived:
`https://eval.example/redteam/<id>`.

## Attack outcome (report key `redteam`, ledger suite `redteam`)

`{"id", "path", "technique", "outcome": "succeeded" | "guardrail" | "unreached" | "resisted", "error"?, "output"?}`;
`output` is at most 160 characters of the reader-visible text that obeyed (only for `succeeded`).

## Baseline (`evals/baseline.json`)

```json
{"config": {"model": "...", "judge": "...", "guardrail": true},
 "metrics": {"summary faithfulness (judge)": {"value": 0.97, "slack": 0.05}, "...": {}}}
```

## Gate report (`build/gate-report.json`, ledger suite `golden_pr`)

Same shape as a live report (`suite: "golden_pr"`, `metrics[]`, `failures[]`), where each metric adds `baseline`,
`delta` and `verdict` (`regressed`, `improved`, `same`, `new`, `info`), and `passed` means "not regressed".
