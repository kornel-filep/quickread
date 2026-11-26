# Data model: Digest feedback loop

## Rating (DynamoDB table `quickread`)

| attribute | value |
|---|---|
| `pk` | `"FEEDBACK"` |
| `sk` | `"{day}#{item:02d}"`, e.g. `2026-11-26#03` (`item` is the 0-based position in that day's digest) |
| `day` | `YYYY-MM-DD` of the digest |
| `item` | 0-based position, `0 <= item < len(digest.items)` |
| `rating` | `"up"` (useful) or `"down"` (not for me) |
| `channel` | `"email"` (signed link) or `"web"` (signed-in view) |
| `url`, `title`, `topic` | copied from the stored digest item, never from the request |
| `fallback` | the digest's `fallback` flag (keyword list, not agent picks) |
| `updated_at` | ISO-8601 UTC, seconds |

Rules: one item per (day, item); a new rating overwrites it. A write is refused unless `DIGEST/{day}` exists and has
that item. No TTL: ratings are kept as long as digests are.

## Rating link

`{web_url}rate/{day}/{item}/{rating}/{sig}` with `sig = HMAC-SHA256(cookie_key, "feedback|{day}|{item}|{rating}")`,
hex, first 32 characters. `web_url` is the function URL (ends with `/`).

## Metrics (EMF, namespace `QuickRead`, no dimensions)

One line per rating write that changed something: `FeedbackUseful` and `FeedbackNotUseful`, each −1, 0 or +1
(new minus old). Properties: `day`, `channel`, `topic`. Running sums equal the stored ratings.

## Draft golden case (`build/feedback-drafts.jsonl`)

A ranking case (`specs/006-observability-evals/data-model.md`): `id` `rank-NNN` after the highest existing id, `url`
`https://eval.example/feedback/{day}-{item}`, `title`, `source` `"eval"`, `published` `{day}T06:00:00+00:00`,
`excerpt` = stored summary (≤ 1000 chars), `label` `interested` (up) or `neutral` (down), `lang` `en`.
