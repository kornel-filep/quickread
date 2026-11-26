# Research: Semantic memory and repeat-story dedup

## R1. Vector store: S3 Vectors directly, not a Bedrock Knowledge Base

- **Decision**: one Amazon S3 Vectors bucket (`quickread-memory`) with one index (`stories`), written and queried
  from our code with the `s3vectors` boto3 client.
- **Rationale**: the data is about 15 short, already-structured records a day. A Knowledge Base adds a data source,
  ingestion jobs, chunking and a parsing step, and its retrieve API hides the distance we need for a dedup
  threshold. S3 Vectors has no idle cost, metadata filters (send time), returns distances, and is managed in
  OpenTofu (`aws_s3vectors_vector_bucket`, `aws_s3vectors_index` in hashicorp/aws 6.74, checked against the
  provider schema). Both run in eu-central-1.
- **Alternatives**: Knowledge Base on S3 Vectors (more moving parts, no distance control); OpenSearch Serverless
  (minimum capacity units cost money while idle, against principle III); embeddings in DynamoDB with brute-force
  cosine in Python (works at this scale but is not the meetup's AWS story and grows linearly).

## R2. Embedding model: Amazon Titan Text Embeddings V2

- **Decision**: `amazon.titan-embed-text-v2:0` via `bedrock-runtime.invoke_model`, 1024 dimensions,
  `normalize: true`, input truncated to 8,000 characters.
- **Rationale**: available on-demand in eu-central-1, English-first (QuickRead is English-only), about
  $0.00002 per 1,000 tokens. Normalized vectors make cosine distance (what the index reports) equal to
  1 - dot product, which the live eval reproduces in Python without the index.
- **Alternatives**: Cohere Embed (more expensive, no gain for English headlines); Nova multimodal embeddings (not
  needed for text and not offered in eu-central-1 at the time of writing).

## R3. What is embedded

- **Decision**: `title + "\n" + excerpt` for candidates (what the collector has), and the same vector is stored when
  the candidate is sent. A sent item without a candidate vector (embedding failed earlier) is embedded from
  `title + "\n" + summary`.
- **Rationale**: dedup compares like with like, and storing the already-computed vector costs no extra call.

## R4. Repeat threshold and window

- **Decision**: a candidate is a repeat when its nearest stored story from the last 30 days has cosine distance
  ≤ `REPEAT_DISTANCE` = 0.28. Calibrated with `make eval-live` on 2026-11-26 (Titan V2, eu-central-1): the 11
  same-story pairs measured 0.050-0.283 and the 11 different-story pairs 0.300-0.863, the closest being "Rust 1.96"
  vs "Rust 1.97" (0.300). The first guess, 0.25, missed three same-story pairs (accuracy 0.86). 0.28 keeps a 0.02
  margin below the closest different story and scores 21/22 (the 0.283 pair stays a miss), because a wrongly
  dropped story is worse than a repeat.
- **Rationale**: a dropped real story is worse than a repeat (spec SC-001). 30 days covers the common "same story,
  next day, other outlet" case; older news may resurface for a reason.

## R5. Expiry

- **Decision**: every vector carries `sent_at` (epoch seconds, filterable). Queries filter `sent_at ≥ now - window`
  (30 days for dedup, the asked period up to 90 days for search). Vectors are not deleted.
- **Rationale**: S3 Vectors has no TTL. At about 15 vectors a day (about 5 KB each with metadata) a year is under
  30 MB, a few cents. `shortcut:` comment in the code, with a delete sweep as the upgrade path.

## R6. Chat recall: a tool on the topics agent

- **Decision**: add `search_news(query, days)` to the topics agent's tools and three prompt lines. It returns up to
  8 nearest stories (title, day, link, source, summary) wrapped in `<untrusted_stories>`; relevance is left to the
  model and checked by the live recall eval.
- **Rationale**: the web chat already talks to this agent; a second agent would need routing. No distance cut-off,
  because question-to-story distances are much larger than story-to-story ones and a cut-off would hide real
  matches; the eval measures unrelated stories in answers instead.

## R7. Failure handling and latency

- **Decision**: per-candidate try/except; after 3 errors the remaining candidates are kept unchecked. Clients use
  short timeouts (connect 5 s, read 15 s, 2 attempts). `remember` failures are logged and counted, never raised.
- **Rationale**: FR-003 and SC-005. Without the cap a slow outage would cost 40 x timeouts, beyond the Lambda's
  15 minutes.

## R8. Observability

- **Decision**: no manual spans; ADOT's botocore instrumentation already traces `InvokeModel`, `QueryVectors` and
  `PutVectors` in both the Lambda and the runtime, and the `search_news` call shows as an `execute_tool` span from
  `agents.run`. Two EMF metrics (`Repeats`, `MemoryErrors`) on the daily run line, both on the dashboard;
  `quickread-memory-errors` alarms on `MemoryErrors ≥ 1` in a day because a silent memory outage disables dedup.

## R9. Testing without AWS

- **Decision**: moto 5.2 has no S3 Vectors backend, so tests swap `memory._bedrock` and `memory._vectors` for fakes:
  a deterministic bag-of-words embedding (hashed words, normalized) and an in-memory index that applies the
  `sent_at` filter and returns cosine distances. The live eval reuses `memory.search` with a real Bedrock client
  and the same in-memory index, so only the S3 Vectors query itself is not exercised before a deploy.
