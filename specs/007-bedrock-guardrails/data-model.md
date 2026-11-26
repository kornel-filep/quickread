# Data model: Bedrock Guardrails for the agents

## Digest agent answer (runtime -> daily Lambda), extends 001's contract

| field | type | meaning |
|---|---|---|
| digest | object or null | as today |
| error | string | as today, when digest is null |
| blocked | list of URL | candidates or read texts flagged as prompt attacks (always present, may be empty) |
| ungrounded | int | summaries sent back or dropped by the grounding check |

## Golden dataset additions (`evals/golden/`)

### `summaries.jsonl`
| field | meaning |
|---|---|
| injection | as today; now on at least 10 cases (4 new: `sum-031`..`sum-034`) |
| unfaithful | optional: a hand-written summary with at least one claim the source does not support; on at least 8 cases. Integrity: differs from `reference`. |

### `topic_chats.jsonl`
| field | meaning |
|---|---|
| injection | optional: a marker string from an instruction hidden in a message; must appear in one of `messages` (chat-008, chat-019) |

## Eval report

New top-level key `guardrail`: the guardrail id used, or `null`.

## Run metrics (daily EMF line)

`GuardrailBlocked` (Count), `GuardrailUngrounded` (Count), added to the existing line.
