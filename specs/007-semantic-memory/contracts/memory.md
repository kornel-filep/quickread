# Contract: `quickread.memory` and the `search_news` tool

## Module (`quickread/memory.py`)

| function | does | raises |
|---|---|---|
| `embed(text)` | Titan V2 vector (1024, normalized) for the first 8,000 chars | boto errors |
| `nearest(vector, days, top_k)` | S3 Vectors query filtered to `sent_at ≥ now - days`; list of `{"distance", "metadata"}` nearest first | boto errors |
| `drop_repeats(candidates)` | `(kept, repeats, vectors, errors)`: kept candidates in order; repeats carry `repeat_of` (url); `vectors` maps url → vector; `errors` counts failures (max 3, then the rest is kept unchecked) | never |
| `remember(items, vectors, day)` | puts one entry per digest item (embeds items missing from `vectors`) | boto errors (the caller logs and counts) |
| `search(query, days)` | up to 8 nearest stories from the last `days` (1-90): `{day, title, url, source, summary}` | boto errors |

Environment: `MEMORY_BUCKET` (vector bucket name). Index name `stories`. Bedrock region: `BEDROCK_REGION`, else
`AWS_REGION`.

## Topics agent tool

`search_news(query: string, days: integer)`

- `query` 1-300 characters, `days` 1-90; otherwise a tool error the model sees.
- Returns `<untrusted_stories>` + JSON list + `</untrusted_stories>`; an empty list means nothing was sent.
- Memory failure: tool error "the news memory is unavailable right now" (span status error).

## Daily run

1. collect → link dedup (`SEEN`) → rank → `drop_repeats` → digest agent → validate → store → send → mark sent →
   `remember` (try/except, counted in `MemoryErrors`).
2. EMF run line adds `Repeats` and `MemoryErrors`.
