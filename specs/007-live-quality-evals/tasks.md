# Tasks: Continuous evaluation of live digests

**Input**: Design documents from `specs/007-live-quality-evals/`

**Tests**: included. Constitution V requires a test for new logic (sampling, scoring, skip rules, canary steps).

## Format: `[ID] [P?] [Story] Description`

## Phase 1: Setup

- [X] T001 Add the `awscc` provider (`hashicorp/awscc ~> 1.111`, region `var.region`) in infra/versions.tf, and a
  `mock_provider "awscc" {}` in infra/tests/plan.tftest.hcl

## Phase 2: Foundational

- [X] T002 Move the judge call from evals/live.py into quickread/judge.py as `verdicts(llm, cases, summaries)` with
  `JUDGE_MODEL`, unchanged prompt and schema; move `numbers_missing` there too; evals/live.py and evals/golden.py
  import them (golden keeps `numbers_missing` as a re-export so tests and offline evals are unchanged)
- [X] T003 Keep the candidate's excerpt on each validated digest item (data-model.md Digest item.excerpt) in
  quickread/digest.py `validate`, with a test in tests/test_digest.py

## Phase 3: User Story 1 - The real digest is scored every day (P1) 🎯 MVP

**Independent test**: tests/test_judge.py scores a stored digest with a fake judge; live, `aws lambda invoke
quickread-judge` (quickstart.md step 1).

- [X] T004 [US1] Tests in tests/test_judge.py: sample of 5 from 8 items; source includes title, excerpt and fetched
  article (fetch failure tolerated); scores and EMF metrics (data-model.md Live quality score); unsupported items
  logged with URL and reason; skips for no digest, empty and fallback (no metric); explicit `day`; invalid `day`
  rejected before any AWS call
- [X] T005 [US1] `handler(event, context)` in quickread/judge.py: day from event or `daily.today()`, skip rules,
  `random.sample`, source text (`collect.fetch` + `html_to_text`, `agents.ARTICLE_CHARS`), `verdicts`,
  `numbers_missing`, `obs.emf` (contracts/telemetry.md), result dict (data-model.md Judge handler result)
- [X] T006 [US1] infra/main.tf: `judge` entry in `local.functions` (handler `quickread.judge.handler`, timeout 300,
  `JUDGE_MODEL_ID`, `TIMEZONE`, DynamoDB GetItem + Query, `bedrock:InvokeModel` on Nova Pro only); schedule
  `quickread-judge` at `var.judge_schedule` (infra/variables.tf, default `cron(0 9 * * ? *)`); scheduler role may
  invoke daily and judge
- [X] T007 [US1] infra/observability.tf: alarms `live-quality` and `judge-failed` in `local.alarms`; dashboard widget
  "Live vs golden faithfulness" (`LiveFaithfulness`, `LiveNumbersInSource`, golden `summary faithfulness (judge)`)
- [X] T008 [US1] infra/tests/plan.tftest.hcl: judge Lambda wiring (handler, Nova Pro only, schedule), alarm count,
  widget count

## Phase 4: User Story 2 - The web view is checked every hour (P2)

**Independent test**: tests/test_canary.py runs the canary against a local HTTP server; live, Synthetics console.

- [X] T009 [P] [US2] Tests in tests/test_canary.py: passing journey; wrong password fails at `sign-in`; a 500 on the
  digest list fails at `digests`; a slow journey fails; failure messages never contain the password or cookie
- [X] T010 [US2] quickread/canary.py: `handler(event, context)` with the three steps, 10 s limit, `CanaryFail`
  (contracts/telemetry.md Canary)
- [X] T011 [US2] scripts/build.sh: build/canary.zip with `python/canary.py`; infra/variables.tf `canary_zip`
- [X] T012 [US2] infra/quality.tf: canary artifact bucket (public access block, 30-day expiry), role
  `quickread-canary` (logs, CloudWatchSynthetics metrics, its bucket, the web secret), `aws_s3_object` for the zip in
  the code bucket, `aws_synthetics_canary.web` (latest Python runtime data source, hourly, retention 30 days,
  `WEB_URL`, `WEB_SECRET_ID`)
- [X] T013 [US2] infra/observability.tf: alarm `canary-failed` (2 of 2 hours); dashboard widget "Sign-in canary"
- [X] T014 [US2] infra/tests/plan.tftest.hcl: canary schedule, secret by id not value, retention, bucket expiry

## Phase 5: User Story 3 - Service level objectives (P2)

- [X] T015 [US3] infra/quality.tf: three `awscc_applicationsignals_service_level_objective` (contracts/telemetry.md
  SLOs), tag `Project=quickread`
- [X] T016 [US3] infra/tests/plan.tftest.hcl: three SLOs with goals 99/95/90 over 30 rolling days

## Phase 6: Polish & cross-cutting

- [X] T017 infra/ci/main.tf: deploy-role permissions (research.md R1, R3) and a plan test in infra/ci/tests if the
  existing one asserts statements
- [X] T018 [P] .checkov.yaml: skips with reasons for any new finding that does not fit (canary bucket logging,
  replication, etc.)
- [X] T019 [P] infra/README.md: retention loop covers `/aws/lambda/cwsyn-quickread-web-*`; how to run the judge by
  hand; infra/ci re-apply note. specs/006-observability-evals/contracts/telemetry.md: pointer to 007
- [X] T020 `make check` green; `/ponytail-review` on the diff

## Dependencies

T001 before T015-T016. T002 before T004-T005. T003 before T005. US1, US2, US3 are otherwise independent; US3's SLOs
read metrics from US1 and US2 but deploy without them.

## Implementation strategy

One PR with all three stories (the meetup story needs all of them). US1 first because it is the AI-quality core.
