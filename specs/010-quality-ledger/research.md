# Research: Quality ledger

## R1 Storage and query

- Decision: S3 JSON Lines + Glue table with partition projection + Athena workgroup.
- Rationale: permanent, SQL by suite and day, ~$0 at ~40 records a day; owner-approved.
- Alternatives: DynamoDB (no SQL trends), CloudWatch only (15-month metric cap, no version tags), Firehose / S3 Tables
  / Timestream (built for millions of records a day).

## R2 One object per suite per run

- Decision: each writer buffers its records and does one `PutObject` per suite.
- Rationale: a handful of objects a day; no small-file problem at this volume; a failed write loses one run's records
  of one suite, never the run.

## R3 Failure codes from messages

- Decision: map existing check messages to codes with an ordered list of (substring, code) in `ledger.codes()`.
- Rationale: the validators already produce clear sentences; changing each to return codes touches every check and
  every test for no extra information. Unknown wording falls back to `other`, so nothing is silently dropped.

## R4 Version tags

- Decision: `GIT_SHA` from `TF_VAR_git_sha` in the deploy job; `MODEL_ID` env in the daily and judge Lambdas;
  prompt hash computed from `agents.DIGEST_SYSTEM` / `agents.PODCAST_SYSTEM`.
- Rationale: the deploy job knows the commit; the Lambdas and the runtime ship from the same zip, so the hash
  matches what the runtime ran.

## R5 Backfill

- Decision: a script with fixed object keys (`backfill.jsonl` per suite and day) so a re-run overwrites.
- Sources: `GetMetricData` for namespace QuickRead (no dimensions: run and live-judge metrics; `Suite=golden`: golden
  live), daily sums (averages for `Live*` and `*Seconds`) over 455 days; Logs Insights on `/aws/lambda/quickread-daily`
  for `podcast failed` and `falling back` over 30 days; DynamoDB `FEEDBACK` items.
