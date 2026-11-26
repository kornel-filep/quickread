# Data model: Continuous evaluation of live digests

## Digest item (DynamoDB `pk=DIGEST, sk=<day>`), changed

Adds `excerpt` (string, ≤ 1000 chars, from the candidate the agent received). Written by `digest.validate`, so only
validated agent digests carry it; fallback items already use the excerpt as their summary. Older items lack it;
the judge treats a missing excerpt as empty.

## Live verdict (log line, not stored)

| field | type | notes |
|---|---|---|
| day | `YYYY-MM-DD` | |
| url | string | item URL |
| supported | bool | judge |
| why | string ≤ 200 | judge's reason, only logged when unsupported |
| numbers_missing | list[str] | deterministic |

## Live quality score (one EMF line per judged day, namespace `QuickRead`, no dimensions)

| metric | unit | value |
|---|---|---|
| `LiveJudged` | Count | items judged (≤ 5) |
| `LiveUnsupported` | Count | items the judge found unsupported |
| `LiveFaithfulness` | None | (judged - unsupported) / judged |
| `LiveNumbersInSource` | None | share of judged items with no number missing from the source |

Property: `day`.

## Judge handler result

`{"status": "scored", "day", "judged", "faithfulness", "numbers_in_source"}` or
`{"status": "skipped", "day", "reason": "no digest" | "empty digest" | "fallback digest"}`.
