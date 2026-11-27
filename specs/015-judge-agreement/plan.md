# Implementation Plan: Judge agreement

**Branch**: `claude/project-thread-mmmf8g` | **Date**: 2026-11-27 | **Spec**: [spec.md](spec.md)

## Summary

New `quickread/agreement.py` (~90 lines): `usefulness()` asks the judge model, in batches of 50, for a useful verdict
and reason per rated story given the owner's topics; `metrics()` computes n, raw agreement, Cohen's kappa with a 95%
interval, the confusion matrix and both 👍 rates; `run(day)` reads every rating (`feedback.ratings()`, moved from
`evals/feedback.py`) and the topics, judges the 200 most recent, and writes one `judge_agreement` ledger object (a
record per story + a summary). The judge Lambda's handler calls `agreement.run(day)` after the faithfulness sample,
also on days it skips faithfulness. OpenTofu: the judge role may `Query` the `FEEDBACK` and `TOPIC` partitions, the
ledger table's suite enum gains `judge_agreement`, and a fifth saved query `judge-agreement` returns the daily trend.

## Technical Context

- **Python 3.14**, boto3, pytest + moto. No new dependency (kappa and its interval are a few lines of arithmetic).
- **Model**: the existing judge model (`JUDGE_MODEL_ID`, Nova Pro), temperature 0, forced tool call
  `record_usefulness` like `judge.verdicts`.
- **Storage**: quality ledger (specs/010), new suite only; no new AWS resource type, so `infra/ci` is unchanged.
- **Cost**: ~200 tokens a story; 200 stories ≈ 40k input tokens ≈ $0.03 a run at the cap, well under a cent today
  (a handful of ratings).
- **Constraints**: ledger writes never raise (existing); judge Lambda timeout 300 s covers 4 batches.

## Constitution Check

- I: spec, plan, tasks in the PR. II: one small module, reuses the judge's call pattern, the ledger writer and the
  rating query (moved, not copied); no CloudWatch metric or alarm (spec assumption); no new dependency.
- III: runs in the existing judge Lambda; zero idle cost. IV: IAM, Glue projection and saved query in OpenTofu.
- V: the judge role only reads (`Query`, limited by `dynamodb:LeadingKeys` to `FEEDBACK` and `TOPIC`); model output is
  validated (unknown index or non-boolean verdict = no verdict); no article text or prompts in records; the metric
  math and the run are unit-tested, including a published kappa example.
- VI: the Bedrock call is traced by ADOT like the faithfulness call; ledger write cannot fail the run. No golden cases:
  the owner's ratings are this judge's reference set (spec assumption).

## Project Structure

`quickread/agreement.py` (new), `quickread/judge.py`, `quickread/feedback.py`, `quickread/ledger.py`,
`evals/feedback.py`, `infra/main.tf`, `infra/ledger.tf`, `specs/010-quality-ledger/contracts/ledger.md`,
`tests/test_agreement.py` (new), README.

## Complexity Tracking

| Addition | Why | Simpler option rejected |
|---|---|---|
| A second judge question (usefulness) | the owner rates usefulness; the faithfulness judge answers a different question | comparing faithfulness with 👍/👎: measures two different things, kappa would mean nothing |
| Re-judging all ratings daily | the summary always describes today's judge model and prompt | judging each story once: a judge change would mix old and new verdicts in one kappa |
