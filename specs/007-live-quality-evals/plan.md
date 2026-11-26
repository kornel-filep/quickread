# Implementation Plan: Continuous evaluation of live digests

**Branch**: `claude/project-thread-04q4ay` | **Date**: 2026-11-26 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/007-live-quality-evals/spec.md`

## Summary

A third Lambda, `quickread-judge`, runs two hours after the daily run. It loads that day's digest from DynamoDB,
samples up to 5 items, rebuilds each item's source (title + the feed excerpt now stored with the item + the article
fetched again, same 8000-character cap as the agent's reader), and asks Nova Pro for verdicts with the exact judge
prompt the golden live evals use (moved from `evals/live.py` to `quickread/judge.py` and shared). It prints one EMF
line (`LiveJudged`, `LiveUnsupported`, `LiveFaithfulness`, `LiveNumbersInSource`) and logs each unsupported item.
A CloudWatch Synthetics canary (Python runtime, plain HTTPS, no browser) signs in to the web view hourly. Three
alarms join `local.alarms`; three Application Signals SLOs (request-based, on CloudWatch metrics) come from the
`awscc` provider because `hashicorp/aws` has no SLO resource. The dashboard gets a live-vs-golden quality chart and
a canary chart.

## Technical Context

**Language/Version**: Python 3.13 (app; the canary runs on the Synthetics Python 3.12 runtime), OpenTofu 1.12

**Primary Dependencies**: existing (boto3, feedparser via collect); new OpenTofu provider `hashicorp/awscc ~> 1.111`
(SLOs only). No new Python packages.

**Storage**: DynamoDB digest items gain `excerpt`; canary artifacts in a new S3 bucket (30-day expiry)

**Testing**: pytest (fake judge, moto DynamoDB, a local HTTP server for the canary); `tofu test` with mocked
`aws`, `awscc` and `random` providers

**Target Platform**: AWS eu-central-1: Lambda arm64, EventBridge Scheduler, CloudWatch Synthetics, Application
Signals, Bedrock (Nova Pro through the `eu.` inference profile)

**Project Type**: serverless app (scheduled jobs + web Lambda + agent runtime)

**Performance Goals**: judge run < 2 minutes (5 fetches with the collector's timeout + one judge call); canary
journey < 10 s

**Constraints**: telemetry never fails a digest (separate Lambda, after the email); no secrets in logs or canary
artifacts; added cost < 3 USD/month; every new log group or artifact store has retention

**Scale/Scope**: 1 judge run/day (≤ 5 items), 24 canary runs/day, 3 SLOs, 3 alarms

## Constitution Check

| Principle | Status |
|---|---|
| I. Spec-driven | spec, plan, tasks precede code; artifacts ship in the same PR. |
| II. Smallest complete change | The judge prompt is moved and shared, not copied. The judge is one entry in the existing `local.functions` map; alarms go into `local.alarms`. The canary is ~40 lines of stdlib + boto3. New provider justified below. |
| III. Serverless-first | Lambda, Scheduler, Synthetics (managed Lambda), Application Signals. No server. |
| IV. IaC with OpenTofu | Every resource, including the SLOs (`awscc`), is in `infra/`. The canary's AWS-created log group gets its retention in the documented one-time loop (same shortcut as `aws/spans`). |
| V. Safety and tests | Judge input from the web is untrusted: the judge prompt treats source text as data (existing golden prompt, with injection cases). The canary reads the password from Secrets Manager at run time and never prints bodies or headers. New logic (sampling, scoring, skip rules, canary steps) has tests. Least privilege: the judge may only call Nova Pro; the canary may read only the web secret and write only its bucket. |
| VI. Observable and evaluated | This feature is VI applied to production: live scores as EMF metrics, alarms, SLOs. The judge's Bedrock call is traced by ADOT like the other Lambdas. Changes to the judge prompt are prevented: it is moved verbatim, so golden scores stay comparable. |

Result: pass. The new provider is recorded in Complexity Tracking.

## Project Structure

### Documentation (this feature)

```text
specs/007-live-quality-evals/
├── spec.md, plan.md, research.md, data-model.md, quickstart.md, tasks.md
├── contracts/telemetry.md   # new metrics, alarms, SLOs, canary (delta to 006 contracts/telemetry.md)
└── checklists/requirements.md
```

### Source Code (repository root)

```text
quickread/judge.py           # NEW: verdicts() (judge prompt moved from evals/live.py), numbers_missing(), handler()
quickread/canary.py          # NEW: Synthetics canary handler (page, sign-in, digest list, 10 s limit)
quickread/digest.py          # validate(): keep the candidate's excerpt on each item
evals/live.py                # uses judge.verdicts()
evals/golden.py              # numbers_missing re-exported from quickread.judge
tests/test_judge.py          # NEW
tests/test_canary.py         # NEW
scripts/build.sh             # + build/canary.zip (python/canary.py)
infra/versions.tf            # + awscc provider
infra/variables.tf           # + judge_schedule, canary_zip
infra/main.tf                # judge in local.functions; judge schedule; scheduler may invoke it
infra/quality.tf             # NEW: canary (bucket, role, canary), SLOs
infra/observability.tf       # + 3 alarms, + 2 dashboard widgets
infra/tests/plan.tftest.hcl  # asserts: judge wiring, canary secret/retention, SLO goals, alarm count
infra/ci/main.tf             # deploy-role permissions: Synthetics, canary bucket, SLOs (Cloud Control)
infra/README.md, specs/006-observability-evals/contracts/telemetry.md (pointer)
```

**Structure Decision**: one new infra file (`quality.tf`) groups the "production quality" resources for the demo;
the judge Lambda reuses the existing function map so it gets ADOT, JSON logs, retention and IAM shape for free.

## Design

```text
07:00 Scheduler ─▶ quickread-daily ─▶ digest (DynamoDB, items now keep their feed excerpt) ─▶ email
09:00 Scheduler ─▶ quickread-judge
                    ├─ dg.get(day) ── skip: none / empty / fallback (log reason, no metric)
                    ├─ sample ≤ 5 items (random)
                    ├─ source = title + excerpt + article text (fetched again, best effort, ≤ 8000 chars)
                    ├─ judge.verdicts(Nova Pro, same prompt as golden) ─▶ supported? why
                    ├─ numbers_missing(summary, source)
                    └─ EMF: LiveJudged, LiveUnsupported, LiveFaithfulness, LiveNumbersInSource (+ day)
hourly Synthetics canary quickread-web ─▶ GET / ─▶ POST /api/login (password from Secrets Manager) ─▶ GET /api/digests
                    └─ CloudWatchSynthetics SuccessPercent, Duration, Failed
Alarms ─▶ SNS quickread-alerts: live-quality (LiveFaithfulness < 0.8), judge-failed, canary-failed (2 h)
SLOs (Application Signals, request-based, rolling 30 d):
  quickread-web-availability   bad = AWS/Lambda Errors(quickread-web)   total = Invocations(quickread-web)  99%
  quickread-sign-in            bad = CloudWatchSynthetics Failed        total = SuccessPercent SampleCount   95%
  quickread-digest-faithful    bad = QuickRead LiveUnsupported          total = QuickRead LiveJudged         90%
```

- The judge Lambda is invoked with `{}` by the schedule (scores today, in `TIMEZONE`) or `{"day": "YYYY-MM-DD"}`
  by hand (FR-007). An invalid day is rejected before any call.
- The judge's verdicts reuse the golden `key_facts` schema with an empty list; only `supported` and `why` are read.
- Request-based SLOs avoid the problem of daily/hourly data in short SLI periods (research R2).

## Complexity Tracking

| Addition | Why needed | Simpler alternative rejected because |
|---|---|---|
| `hashicorp/awscc` provider | Application Signals SLOs have no `hashicorp/aws` resource (checked in 6.74); awscc is HashiCorp's Cloud Control provider for exactly this gap | CLI step breaks principle IV; an inline CloudFormation stack nests a second IaC tool and state |
| Third Lambda (`quickread-judge`) | judging must not delay or risk the digest email (VI: telemetry must not fail a run) and needs its own Bedrock permission | inside the daily Lambda: couples a failure domain and widens the daily role |
| Canary artifact bucket | Synthetics requires an S3 artifact location | none: it is mandatory |
| `excerpt` on stored digest items | the judge must see what the agent saw (spec edge case) | refetch only: paywalled or dead pages would count true summaries as unsupported |
