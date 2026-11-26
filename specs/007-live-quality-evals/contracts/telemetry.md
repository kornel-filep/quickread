# Contract: live quality telemetry (adds to specs/006-observability-evals/contracts/telemetry.md)

## Judge Lambda `quickread-judge`

| input | effect |
|---|---|
| `{}` (schedule, `var.judge_schedule`, default 09:00 `var.timezone`) | score today's digest |
| `{"day": "YYYY-MM-DD"}` (by hand) | score that day; any other `day` value → `ValueError`, no calls |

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

Hourly. Steps: `GET /` (200, HTML) → `POST /api/login` with the password from secret `quickread/web` (204 and a
`session` cookie) → `GET /api/digests` with that cookie (200, JSON with `days`). Whole journey ≤ 10 s. A failure
raises `CanaryFail("<step>: <reason>")`; the message never contains a body, header, password or cookie.
Environment: `WEB_URL` (Function URL), `WEB_SECRET_ID`. Artifacts: `s3://quickread-canary-*/`, 30 days.

## Logs

| log group | retention |
|---|---|
| `/aws/lambda/quickread-judge` | 30 d (managed like the other Lambdas) |
| `/aws/lambda/cwsyn-quickread-web-*` | created by Synthetics; 30 d set by the one-time loop in infra/README.md (shortcut) |
