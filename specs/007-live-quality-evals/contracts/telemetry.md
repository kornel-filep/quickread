# Contract: live quality telemetry (adds to specs/006-observability-evals/contracts/telemetry.md)

## Judge Lambda `quickread-judge`

| input | effect |
|---|---|
| `{}` (schedule, `var.judge_schedule`, default 09:00 `var.timezone`) | Score up to five eligible summaries for today. Require consent and at least three contributing readers. |
| `{"day": "YYYY-MM-DD"}` (by hand) | score that day; any other `day` value → `ValueError`, no calls |

The judge skips a day without a qualifying group. A closed table stops processing.
The agreement check uses only public story facts and eligible ratings.
Keep private text, labels and ratings out of operational telemetry.

## Metrics (namespace `QuickRead`, EMF from `quickread-judge`)

`LiveJudged`, `LiveUnsupported` (Count), `LiveFaithfulness`, `LiveNumbersInSource` (None, 0-1). Native:
`CloudWatchSynthetics` `SuccessPercent`, `Duration`, `Failed` (dimension `CanaryName=quickread-web`).

## Alarms (added to `local.alarms`, all → SNS `quickread-alerts`)

| alarm | condition |
|---|---|
| `quickread-live-quality` | `QuickRead LiveFaithfulness` Minimum < 0.8 in 1 h; missing data = not breaching |
| `quickread-judge-failed` | `AWS/Lambda Errors` (quickread-judge) Sum ≥ 1 in 1 h |
| `quickread-canary-failed` | `CloudWatchSynthetics SuccessPercent` (quickread-web) Average < 100 in 2 of 2 one-hour periods |

## SLOs (Application Signals, request-based, rolling 30 days)

| SLO | bad events | total events | goal |
|---|---|---|---|
| `quickread-web-availability` | `AWS/Lambda Errors` (quickread-web) Sum | `AWS/Lambda Invocations` (quickread-web) Sum | 99% |
| `quickread-sign-in` | `CloudWatchSynthetics Failed` (quickread-web) Sum | `CloudWatchSynthetics SuccessPercent` (quickread-web) SampleCount | 95% |
| `quickread-digest-faithful` | `QuickRead LiveUnsupported` Sum | `QuickRead LiveJudged` Sum | 90% |

## Canary `quickread-web`

Each hour, load the reader HTML and sign in with the synthetic credentials from `CANARY_SECRET_ID`.
Require HTTP 200 and a `__Host-reader` cookie. List digests for the empty account. Sign out.
Complete the journey within ten seconds. Use `WEB_URL`. Keep artifacts in `s3://quickread-canary-*/` for 30 days.
Report the failed step and error type only. Never include a header, credential or response body.
The canary has no administrator access. The test account cannot use reader features or receive a briefing.

## Logs

| log group | retention |
|---|---|
| `/aws/lambda/quickread-judge` | 30 d (managed like the other Lambdas) |
| `/aws/lambda/cwsyn-quickread-web-*` | created by Synthetics; 30 d set by the one-time loop in infra/README.md (shortcut) |
