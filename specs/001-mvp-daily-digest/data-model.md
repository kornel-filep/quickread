# Data model: QuickRead MVP

One DynamoDB table, `quickread` (on-demand, point-in-time recovery on, TTL attribute `ttl`).
Keys: `pk` (string), `sk` (string).

| Entity | pk | sk | Attributes |
|---|---|---|---|
| Topic | `TOPIC` | topic id (slug of name) | `name`, `category`, `kind` (`interest` / `not_interested`), `keywords` (list of strings), `weight` (1 to 3), `updated_at` (ISO UTC), `version` (int) |
| Topic change | `HISTORY` | `<ISO UTC>#<8 hex>` | `topic_id`, `action` (`add` / `update` / `remove` / `undo`), `before` (topic map or absent), `after` (topic map or absent), `undone` (bool) |
| Digest | `DIGEST` | `YYYY-MM-DD` (local date) | `intro`, `items` (list of maps: `title`, `url`, `summary`, `reason`, `topic`), `fallback` (bool), `created_at` |
| Sent marker | `SEEN` | sha256 of normalised URL | `ttl` (epoch seconds, 90 days) |

## Validation rules

- Topic: `name` 1 to 60 chars; `category` 1 to 40; `kind` in the two values; `keywords` 1 to 20
  items, each 2 to 40 chars, stored lower-case; `weight` integer 1 to 3. Id = lower-case name with
  runs of non-alphanumerics replaced by `-`.
- Digest item: URL must be a candidate URL; `summary` 1 to 600 chars; `reason` 1 to 200 chars;
  1 to 15 items; no duplicate URLs; neither the candidate text nor the summary may hit a
  non-interest keyword. Title and URL are taken from the candidate, not from the model.

## State transitions

- Every topic write is one DynamoDB transaction: the topic put/delete (conditioned on the
  expected `version`, or on non-existence for adds) plus the history entry. A failed condition
  means someone else changed it; the agent is told to re-read.
- Undo: take the newest history entry that is not an undo and not `undone`; restore its `before`
  (or delete when absent) conditioned on the topic still matching its `after` version; mark it
  `undone` and write an `undo` entry, all in one transaction.
