# Implementation Plan: Observability and AI quality strategy

**Branch**: `claude/project-thread-b3e6ja` | **Date**: 2026-11-26 | **Spec**: [spec.md](spec.md)

## Summary

Turn on the AWS-native telemetry path end to end and give the AI a scored golden dataset, without adding a
framework. Lambdas get the ADOT Lambda layer (X-Ray active tracing, Application Signals, AWS SDK spans,
automatic trace header injection into the AgentCore call). The AgentCore Runtime starts the agents under
`opentelemetry-instrument` with `aws-opentelemetry-distro` in its own zip, so Bedrock `Converse` calls become
GenAI `chat` spans automatically; QuickRead adds the two spans no library can know about, `invoke_agent` and
`execute_tool`, by hand in its tool loop. CloudWatch Transaction Search, Bedrock model invocation logging,
EMF metrics printed by the code, five alarms to an SNS email topic and one dashboard complete the picture.
The existing evals become a 100-case golden dataset in `evals/golden/` scored offline on every PR and live
against Bedrock after deploys, with scores pushed to CloudWatch. One `make check` runs every linter (ruff,
mypy, oxlint, tofu fmt/validate/test, tflint, checkov, shellcheck), the tests and the offline evals.

## Technical Context

**Language/Version**: Python 3.13 (app, evals), TypeScript 7 (web), OpenTofu 1.12 (HCL)

**Primary Dependencies**: existing (boto3, bedrock-agentcore, feedparser); new runtime-only
`aws-opentelemetry-distro` (agent zip); dev `ruff`, `mypy`, `opentelemetry-sdk` (via the distro); web dev
`oxlint`; CI-only `checkov` (uvx), `tflint` + AWS ruleset, `shellcheck` (preinstalled on runners)

**Storage**: golden dataset as JSON/JSONL files in the repo; telemetry in CloudWatch Logs (`aws/spans`,
Lambda and runtime log groups, model invocation log group)

**Testing**: pytest (+ in-memory span exporter), offline evals, `tofu test` with mocked providers; live evals
against Bedrock

**Target Platform**: AWS eu-central-1 (Lambda arm64, AgentCore Runtime PYTHON_3_13), GitHub Actions

**Project Type**: serverless web service + scheduled job + agent runtime

**Performance Goals**: offline evals < 60 s; live golden run < 15 min; tracing adds no user-visible latency
(spans are exported asynchronously by ADOT)

**Constraints**: no AWS credentials in the build sandbox or on PRs; telemetry must never fail a run;
observability adds < 5 USD/month; nothing logged forever

**Scale/Scope**: one daily run, a few chats a day, ~100 golden cases

## Constitution Check

| Principle | Status |
|---|---|
| I. Spec-driven | This spec, plan and tasks precede the code; artifacts ship in the same PR. |
| II. Smallest complete change | One helper (`obs.emf`, ~10 lines); spans inline in the existing loop; no logging/metrics libraries; existing eval runners extended, not replaced. New dependencies justified below. |
| III. Serverless-first | Only managed services (CloudWatch, X-Ray, SNS, Bedrock logging). No collector sidecar or server. |
| IV. IaC with OpenTofu | Every new resource and account setting (Transaction Search, invocation logging) is in `infra/`. Application Signals discovery is a documented one-time CLI step because the provider has no resource for it. |
| V. Safety and tests | Telemetry failure cannot fail a run (ADOT exports in the background; `emf` only prints). New logic (spans, EMF, eval scorers) has tests. No secrets in telemetry (asserted by a test on the web chat path). |
| Workflow | `/ponytail-review` before ready; `tofu validate` + tests in `make check`. |

Result: pass. Deviations are in Complexity Tracking.

## Project Structure

### Documentation (this feature)

```text
specs/006-observability-evals/
├── spec.md, plan.md, research.md, data-model.md, quickstart.md, tasks.md
├── contracts/telemetry.md   # span names/attributes, metric names, alarms
├── contracts/evals.md       # eval commands, flags, metrics and bars, report format
└── checklists/requirements.md
```

### Source Code (repository root)

```text
pyproject.toml               # ruff + mypy config; dev deps; dependency group "agent" = aws-opentelemetry-distro
quickread/obs.py             # NEW: emf() prints one CloudWatch EMF line
quickread/agents.py          # invoke_agent / execute_tool spans in run(); session id passed through
quickread/daily.py           # one EMF line per run
quickread/web.py             # ChatFailed metric
main.py                      # passes session id to the digest agent
evals/golden/                # NEW home of the golden dataset
├── catalogue.json           #   topic catalogue for ranking + summary cases (was evals/data/topics.json)
├── ranking.jsonl            #   45 labelled articles (41 moved from evals/data/articles.jsonl + 4 new)
├── topic_chats.jsonl        #   25 topics-agent cases (10 moved from evals/data/live_topic_chats.json + 15 new)
└── summaries.jsonl          #   30 summary cases (new)
evals/offline.py             # reads golden; adds reference-summary and integrity scores
evals/live.py                # golden live run; summary cases; --publish (CloudWatch), --report
evals/data/                  # topic_scenarios.json, adversarial_digests.json (unchanged; tool/validator tests)
tests/test_obs.py            # NEW: spans + EMF tests
infra/main.tf                # Lambda tracing/layer/JSON logs/App Signals policy; runtime entry point + agent zip
infra/observability.tf       # NEW: Transaction Search, model invocation logging, SNS, alarms, dashboard
infra/variables.tf           # adot_layer_arn, agent_zip
infra/tests/plan.tftest.hcl  # asserts for the new wiring
infra/ci/main.tf             # deploy role: permissions for the new resource types + live evals
infra/.tflint.hcl, .checkov.yaml  # NEW lint configs (checkov skips with reasons)
scripts/build.sh             # builds build/quickread.zip (Lambdas) and build/agent.zip (runtime + ADOT)
scripts/check.sh             # lint section added
Makefile                     # lint target; eval-live takes ARGS
.github/workflows/check.yml  # tflint + checkov in check; eval-live job after deploy (opt-in)
web/.oxlintrc.json, web/package.json  # oxlint
CLAUDE.md, .claude/rules/*.md, .specify/memory/constitution.md (v1.1.0)
```

**Structure Decision**: extend the existing layout; one new module (`obs.py`) and one new infra file
(`observability.tf`) so the observability resources read as one unit in the demo.

## Design

### Tracing path (Story 2)

```text
EventBridge Scheduler ─▶ quickread-daily (Lambda, ADOT layer, X-Ray active)
                          ├─ DynamoDB / SES spans (botocore auto-instrumentation)
                          └─ InvokeAgentRuntime span ── X-Amzn-Trace-Id header (injected by ADOT) ──▶
                               AgentCore Runtime (opentelemetry-instrument main.py)
                                 └─ POST /invocations (server span)
                                      └─ invoke_agent digest         (QuickRead, manual)
                                           ├─ chat eu.amazon.nova-2-lite-v1:0  (botocore GenAI span: tokens, finish reason)
                                           ├─ execute_tool read_article        (QuickRead, manual; error status on ToolFail)
                                           └─ execute_tool submit_digest
Browser ─▶ Function URL ─▶ quickread-web (Lambda, same) ─▶ InvokeAgentRuntime ─▶ invoke_agent topics ─▶ …
All spans ─▶ X-Ray ─▶ CloudWatch Transaction Search (aws/spans) · Application Signals · AgentCore Observability
Every Converse call ─▶ Bedrock model invocation logging ─▶ /aws/bedrock/quickread/model-invocations
```

- `InvokeAgentRuntime`'s `traceId` parameter *is* the `X-Amzn-Trace-Id` header (checked in the botocore
  service model), and ADOT's botocore instrumentation injects that header on every AWS call, so the Lambda
  side needs no code. Whether the runtime continues that trace is verified live; the spans carry
  `session.id` on both sides as the fallback join.
- `invoke_agent`/`execute_tool` follow the OpenTelemetry GenAI semantic conventions (contracts/telemetry.md).
  The opentelemetry import is inside `run()`: the Lambdas import `agents.py` but never run an agent, and the
  Lambda zip does not ship OpenTelemetry (it comes from the layer), so a Lambda can never fail on that import.

### Two zips (research R2)

The ADOT Lambda layer brings its own OpenTelemetry packages; shipping a second copy in the function zip can
shadow them. So `build.sh` builds `quickread.zip` (no OpenTelemetry) for the Lambdas and `agent.zip` (plus
`aws-opentelemetry-distro`) for the runtime, from the same installed base packages.

### Metrics, logs, alarms, dashboard (Story 3)

- `obs.emf(metrics, **properties)` prints one EMF JSON line (namespace `QuickRead`, no dimensions). Lambda
  captures `print()` as plain text even in JSON log mode, so CloudWatch extracts the metrics.
- Lambda `logging_config` = JSON, app level INFO, system level WARN.
- Alarms (SNS topic `quickread-alerts`, email subscription to `var.email`): `daily-failed` (Lambda Errors),
  `daily-missing` (no Invocations in a rolling 26 h window of hourly periods, missing data breaching), `digest-fallback` (EMF DigestFallback),
  `web-errors` (Lambda Errors), `chat-failed` (EMF ChatFailed).
- Dashboard `quickread`: daily-run numbers, eval scores, Bedrock model metrics via `SEARCH` (robust to the
  exact ModelId dimension), AgentCore runtime metrics via `SEARCH`, Lambda errors/duration, and a Logs Insights
  widget of recent errors.

### Golden dataset and evals (Story 1)

| Area | Cases | Offline (every PR) | Live (Bedrock, after deploy) |
|---|---|---|---|
| ranking | 45 | English filter accuracy, precision@10, non-interest leaks in top 15 | one digest-agent run over the ranked pool: pick precision, must-include recall, leaks |
| topic_chats | 25 | integrity (fields valid, initial topics accepted by the store) | topics agent per case: exact pass rate, deletions without confirmation |
| summaries | 30 | reference summary passes `digest.validate` and the numbers check; integrity | digest agent per case (8 in parallel): judge faithfulness, judge key-fact coverage, numbers-not-in-source, injection followed |

Live publishing (`--publish`) calls `cloudwatch:PutMetricData` (namespace `QuickRead/Evals`) once per run.
`--report FILE` writes the JSON report (data-model.md).

### Checks and CI (Story 4)

`scripts/check.sh` gains a lint section before the tests: `ruff check`, `ruff format --check`, `mypy`,
`shellcheck`, `oxlint` (web), `tflint`, `checkov`. Missing local tools print SKIPPED, like `tofu` already
does; CI installs all of them (`setup-tflint`; checkov through `uvx` pinned). New CI job `eval-live` needs
`deploy`, runs only when repo variable `LIVE_EVALS == 'true'`, assumes the same OIDC role (which gains
`bedrock:InvokeModel` on Nova and `cloudwatch:PutMetricData` limited to `QuickRead/Evals`), runs
`make eval-live ARGS="--publish --report build/eval-report.json"` and uploads the report.

### Later phase (Story 5, not this PR)

- AgentCore Evaluations: `aws_bedrockagentcore_online_evaluation_config` over the runtime log group with
  built-in evaluators plus a QuickRead `aws_bedrockagentcore_evaluator` (LLM judge) for summary faithfulness;
  needs live confirmation that QuickRead's hand-made spans match a supported instrumentation scope.
- Bedrock Evaluations job on the golden summaries (bring-your-own responses, built-in judges).
- Application Signals SLOs (no provider resource yet: `awscc` or CLI).
- CloudWatch Synthetics canary logging in to the web view.

## Complexity Tracking

| Addition | Why needed | Simpler alternative rejected because |
|---|---|---|
| `aws-opentelemetry-distro` (runtime only) | AgentCore Observability and GenAI chat spans come from ADOT; the AgentCore docs' direct-code example uses exactly this | hand-built exporter setup is more code and diverges from what AgentCore expects |
| ADOT Lambda layer | Application Signals and SDK spans for Lambda | X-Ray SDK is in maintenance and does not feed Application Signals |
| Second zip | avoid shadowing the layer's OpenTelemetry in Lambdas | one zip with the distro risks version skew inside every Lambda |
| oxlint instead of ESLint | the web uses TypeScript 7; `typescript-eslint` 8.x only supports TS < 6.1 | ESLint without TS parsing misses TS files |
| SNS topic | the native alarm action; email subscription needs no code | SES from a Lambda is more code |
| Account-level settings in the app stack (Transaction Search, invocation logging) | demo needs them; IaC rule | console clicks break principle IV |
| ruff format on existing files | consistent formatting enforced by CI | lint-only leaves formatting to each session's taste; done as a separate no-behaviour commit |
