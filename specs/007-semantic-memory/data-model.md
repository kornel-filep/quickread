# Data model: Semantic memory and repeat-story dedup

## Memory entry (S3 Vectors, bucket `quickread-memory`, index `stories`)

| field | type | notes |
|---|---|---|
| key | string | `sha256(url)` hex, same as the DynamoDB `SEEN` item; a re-put overwrites |
| data.float32 | 1024 floats | Titan Text Embeddings V2, normalized |
| metadata.sent_at | number | epoch seconds of the send; filterable; queries use `$gte` |
| metadata.day | string | `YYYY-MM-DD` digest day; filterable |
| metadata.url | string | non-filterable |
| metadata.title | string | non-filterable, candidate title (≤ 300 chars) |
| metadata.source | string | non-filterable, feed URL |
| metadata.summary | string | non-filterable, the summary the reader saw (≤ 600 chars) |

Index: `data_type = float32`, `dimension = 1024`, `distance_metric = cosine`,
`non_filterable_metadata_keys = [url, title, source, summary]`.

Validation: entries are written only from a digest that passed `digest.validate` (or the keyword fallback), so title,
link and source come from the collector, never from the model.

## Golden dedup pair (`evals/golden/dedup.jsonl`)

| field | type | notes |
|---|---|---|
| id | string | `dup-NNN`, unique across the golden set |
| a, b | object | `{title, excerpt}`; excerpt 1-1000 chars |
| same_story | bool | true when b reports the same event as a |
| note | string | why (e.g. "next release, not the same story") |

At least 20 pairs, both labels present, including same-topic-different-event pairs.

## Golden recall case (`evals/golden/recall.jsonl`)

| field | type | notes |
|---|---|---|
| id | string | `rec-NNN` |
| stories | list | `{url, title, source, summary, days_ago}`; `eval.example` URLs, `days_ago` 0-89 |
| question | string | 1-2000 chars, what the reader types |
| expect | list of url | stories the answer must name (empty = "nothing found" case) |
| exclude | list of url | stories the answer must not name (other subjects, or outside the period) |

At least 5 cases; every `expect` and `exclude` url is one of the case's stories.

## Daily run metrics (EMF, namespace `QuickRead`)

`Repeats` (candidates dropped as repeats) and `MemoryErrors` (failed embed/query/put operations) join the existing
run line.
