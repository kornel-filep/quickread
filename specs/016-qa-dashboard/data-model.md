# Data model: QuickRead QA dashboard

No new store. Runs live in CodeBuild (90 days of build history) plus their reports in S3; history lives in the ledger.

## Run (a CodeBuild build of project `quickread-qa-evals`)

| Field | Source | Notes |
|---|---|---|
| `id` | build id after `quickread-qa-evals:` | UUID; the API only accepts `^[0-9a-f-]{36}$` |
| `status` | `buildStatus` / `currentPhase` | `queued` (IN_PROGRESS in phase QUEUED/SUBMITTED/PROVISIONING), `running`, `passed` (SUCCEEDED), `failed` (FAILED: a bar missed or the run broke), `errored` (FAULT, TIMED_OUT, STOPPED) |
| `suites` | env `SUITES` | comma list, subset of the suite ids below |
| `model`, `judge` | env `MODEL_ID`, `JUDGE_MODEL_ID` | from the allow-lists; the judge may be the model under test (specs/018-compare-runs) |
| `guardrail` | env `GUARDRAIL` | `on` / `off` |
| `git_sha` | env `GIT_SHA` (project) | commit whose source the build ran |
| `started`, `ended` | `startTime`, `endTime` | ISO UTC |
| `log_url` | `logs.deepLink` | CloudWatch console |
| reports | `s3://quickread-qa-<acct>/runs/<id>/live.json`, `offline.json` | `evals/live.py` / `evals/offline.py --report` shape |

State transitions: queued → running → passed | failed | errored.

## Suites

| id | What runs |
|---|---|
| `chats`, `ranking`, `summaries`, `podcasts`, `dedup`, `recall`, `guardrail`, `redteam` | sections of `evals/live.py --only`; `redteam` (specs/014-eval-gate-redteam) also writes one ledger record per attack |
| `offline` | `evals/offline.py` (no model calls) |

`guardrail` turns the guardrail on for the whole run and adds its screening/grounding scores; the form's guardrail
switch without the `guardrail` suite runs the agents behind the guardrail without those extra scores.

## Eval point (Athena row)

`suite` (`golden_live` | `golden_offline`), `metric` (= ledger `subject`), `at` (ledger `ts`), `value` (`score`),
`passed`, `git_sha`, `model` (`model_id`), `judge` (`judge_model`), `source` (`ci` | `qa`).

## Production point (Athena row)

`day`, `measure` (label from research R4), `value` (0..1, kappa may be negative), `n` (records behind it).
