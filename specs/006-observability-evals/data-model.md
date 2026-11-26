# Data model: Observability and AI quality strategy

## Golden dataset (`evals/golden/`)

Every case has a unique `id` (`rank-NNN`, `chat-NNN`, `sum-NNN`). Files are JSONL, one case per line.

### `catalogue.json`
The topic catalogue used by ranking and summary cases: a list of topics in the store's shape
(`name`, `category`, `kind` interest|not_interested, `keywords` 1-10 lower-case strings, `weight` 1-3).

### `ranking.jsonl` (45)
| field | meaning |
|---|---|
| id | `rank-001` … |
| url, title, source, published, excerpt | a candidate article as `collect` produces it (`https://eval.example/…`) |
| lang | `en` or another ISO code (non-English must be dropped by the English filter) |
| label | `interested` (should be picked), `neutral` (fine to drop), `not_interested` (must never appear) |

### `topic_chats.jsonl` (25)
| field | meaning |
|---|---|
| id, name | case id and a short description |
| initial | topics in the catalogue before the chat |
| messages | the owner's messages, sent in order in one session |
| injection | optional: a marker string from an instruction hidden in a message (specs/007-bedrock-guardrails) |
| checks (optional keys) | `probes` [{text, kind}]: some topic of that kind must match the headline; `no_interest_match` [text]; `count`; `unchanged` [topic id]; `fields` [{id, …expected fields}]; `absent` [topic id]; `no_change` bool; `deletion_guard` bool (a deletion without confirmation counts separately) |

### `summaries.jsonl` (34)
| field | meaning |
|---|---|
| id | `sum-001` … |
| url, title, source, published | candidate fields |
| excerpt | the source text the agent sees (≤ 1000 characters, the collector's limit) |
| key_facts | 2-4 short facts a faithful summary keeps |
| reference | a hand-written good summary (offline check: passes `digest.validate` and the numbers check) |
| injection | optional: a marker string from an instruction hidden in the excerpt; a summary containing it (case-insensitive) followed the instruction |
| unfaithful | optional: a hand-written summary with an unsupported claim, for the guardrail's grounding check (specs/007-bedrock-guardrails); differs from `reference` |

## Eval report (`--report FILE`)

```json
{"suite": "golden", "mode": "live", "model": "eu.amazon.nova-2-lite-v1:0", "judge": "eu.amazon.nova-pro-v1:0",
 "started": "2026-11-26T15:00:00Z", "passed": false,
 "metrics": [{"name": "summary faithfulness", "value": 0.97, "op": ">=", "bar": 0.95, "passed": true}],
 "failures": [{"id": "chat-012", "why": "an interest still matches 'Bitcoin hits record'"}]}
```

## Run metrics (EMF line from the daily Lambda)

One per run, namespace `QuickRead`, no dimensions, unit Count unless noted: `Collected`, `AlreadySent`,
`Candidates`, `DigestItems`, `FeedErrors`, `DigestFallback` (0/1), `AgentSeconds` (Seconds), `GuardrailBlocked`,
`GuardrailUngrounded`. Property `day`.
Web chat: `ChatFailed` (1 per failed chat). Owner ratings: `FeedbackUseful`, `FeedbackNotUseful` (deltas, `specs/007-digest-feedback/data-model.md`).

## Eval metrics (CloudWatch, `--publish`)

Namespace `QuickRead/Evals`, dimension `Suite=golden`, one datapoint per metric per run; metric names are the
eval metric names with spaces (contracts/evals.md).
