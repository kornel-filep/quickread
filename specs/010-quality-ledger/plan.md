# Implementation Plan: Quality ledger

**Branch**: `claude/project-thread-i171qc` | **Date**: 2026-11-27 | **Spec**: [spec.md](spec.md)

## Summary

`quickread/ledger.py` writes a list of records as one JSON Lines object per suite and run to
`s3://quickread-quality-*/ledger/suite=<suite>/dt=<day>/…jsonl`, adding the common fields (time, commit, trace id) and
never raising. `ledger.codes()` maps check messages to stable failure codes. The digest and podcast agents return
their per-submit errors (`attempts`); the daily Lambda writes `digest_check`, `podcast_check` and `run` records, the
judge writes `live_judge`, the web Lambda writes `feedback`. `python -m quickread.ledger <suite> <report.json>` turns
an eval report into `golden_offline` / `golden_live` records in CI. `scripts/ledger_backfill.py` imports CloudWatch
metric history, 30 days of check failures from the daily Lambda's log and the stored ratings. OpenTofu adds the bucket,
a Glue table with partition projection, an Athena workgroup and four saved queries (`infra/ledger.tf`); the deploy
role in `infra/ci` gains those resource types.

## Technical Context

- **Python 3.14**, boto3 (already a dependency), pytest + moto for tests. No new dependency.
- **Storage**: S3 Standard, JSON Lines, Hive-style `suite=/dt=` prefixes; Glue table with `org.openx.data.jsonserde`
  and partition projection (`suite` enum, `dt` date), so no crawler and no `MSCK REPAIR`.
- **Query**: Athena engine v3 workgroup `quickread`, results under `athena-results/` (expire after 30 days),
  enforced workgroup settings, SSE-S3, 1 GB scan cutoff per query.
- **Writers**: daily (3 PUTs a run), judge (1), web (1 per rating), CI (1-2 per deploy). Only `s3:PutObject` on
  `ledger/*`; nothing reads or deletes from the app.
- **Version tags**: `GIT_SHA` Lambda env from `var.git_sha` (CI sets `TF_VAR_git_sha=$GITHUB_SHA`); `MODEL_ID` env
  added to the daily and judge Lambdas (the runtime already has it); `prompt_hash` = first 12 hex of sha256 of the
  agent's system prompt (same package version in Lambda and runtime).
- **Constraints**: telemetry must not fail a run (constitution VI) → every write is wrapped and logs a warning.

## Constitution Check

- I: spec, plan, tasks in the PR; the podcast fix has its own bug assessment. II: one module (~80 lines), one script,
  one `.tf` file; reuses the report format of `evals/live.py` and the existing EMF numbers; no new dependency.
- III: S3, Glue Data Catalog and Athena are pay-per-use with zero idle cost. IV: all in OpenTofu, deploy role in
  `infra/ci` (applied by Kornel).
- V: least privilege (PutObject on one prefix); no article text, prompts or secrets in records (field allow-list,
  300-character reason cap, tests); new logic (codes, record shaping, backfill parsing) is tested.
- VI: the ledger is a telemetry sink that cannot fail a run; S3 calls are traced by ADOT; no new log group.

## Project Structure

`quickread/ledger.py` (new), `quickread/agents.py`, `quickread/daily.py`, `quickread/judge.py`,
`quickread/feedback.py`, `evals/offline.py`, `scripts/ledger_backfill.py` (new), `infra/ledger.tf` (new),
`infra/main.tf`, `infra/variables.tf`, `infra/tests/plan.tftest.hcl`, `infra/ci/main.tf`, `.checkov.yaml`,
`.github/workflows/check.yml`, `specs/006-observability-evals/contracts/telemetry.md`, README, tests.

## Complexity Tracking

| Addition | Why | Simpler option rejected |
|---|---|---|
| S3 bucket + Glue table + Athena workgroup | permanent, SQL-queryable history (owner's choice) | CloudWatch only: metrics end after 15 months and carry no versions; DynamoDB: no SQL over time |
| `var.git_sha` | ties every live record to a commit | reading the commit from the zip: changes every build's hash for no gain |
