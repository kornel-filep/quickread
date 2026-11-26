# Research: Observability and AI quality strategy

Facts checked on 2026-11-26 in this session (no AWS credentials: docs, provider schema, library sources).

## R1. AgentCore Runtime tracing for a direct-code (zip) agent

- **Decision**: add `aws-opentelemetry-distro` to the runtime zip and set the runtime entry point to
  `["opentelemetry-instrument", "main.py"]`.
- **Rationale**: the AgentCore direct-code Python guide shows exactly `'entryPoint': ['opentelemetry-instrument',
  'main.py']` with the comment "if not adding otel dependency, remove opentelemetry-instrument from entrypoint
  array". CloudWatch Transaction Search is a stated prerequisite.
- **Alternatives**: no ADOT (runtime-level metrics only, no model/tool spans); a framework (Strands) that
  instruments itself (rejected: hides the telemetry, rewrites the agent loop).

## R2. Lambda tracing and Application Signals

- **Decision**: ADOT Python Lambda layer `arn:aws:lambda:eu-central-1:615299751070:layer:AWSOpenTelemetryDistroPython:<n>`,
  `AWS_LAMBDA_EXEC_WRAPPER=/opt/otel-instrument`, X-Ray active tracing, managed policy
  `CloudWatchLambdaApplicationSignalsExecutionRolePolicy`; layer ARN is a variable.
- **Rationale**: CloudWatch "Enable your applications on Lambda" documents these settings. Version: the ADOT
  docs list `:30`, the GitHub release page lists `:29` for v0.21.0; default `:30`, to be confirmed with
  `aws lambda list-layer-versions --layer-name AWSOpenTelemetryDistroPython --region eu-central-1` before merge.
  arm64 and python3.13 support are not stated on either page: **verify live**.
- **Two zips**: the layer puts its own OpenTelemetry packages on the path; the function zip must not ship a
  second copy, so the Lambda zip excludes the distro (plan "Two zips").
- **One-time step**: Application Signals discovery (`aws application-signals start-discovery`), no provider
  resource exists.

## R3. Trace propagation Lambda → runtime

- **Decision**: no code; rely on ADOT's botocore instrumentation injecting `X-Amzn-Trace-Id`.
- **Rationale**: in the botocore service model, `InvokeAgentRuntime.traceId` is serialized as header
  `X-Amzn-Trace-Id` (`traceParent` → `traceparent`, `baggage` → `baggage`). The AgentCore observability page
  says "To propagate a trace ID, invoke the AgentCore runtime with the parameter traceId=<traceId> set." ADOT's
  botocore instrumentation injects exactly that header ("Only the x-ray header is propagated by AWS services").
- **Checked offline**: with the botocore instrumentation active, an `invoke_agent_runtime` call inside a span sent
  `X-Amzn-Trace-Id: Root=1-<that trace id>;Parent=…;Sampled=1`; a `Converse` call inside `invoke_agent` produced a
  child `chat eu.amazon.nova-2-lite-v1:0` span with token usage and finish reason.
- **Fallback**: both sides record `session.id`; join by it if the runtime starts a new trace. **Verify live**
  that the runtime continues the trace.

## R4. GenAI spans for Bedrock Converse

- **Decision**: rely on `opentelemetry-instrumentation-botocore` (bundled in the distro, 0.66b2) for `chat`
  spans; add `invoke_agent` and `execute_tool` spans by hand.
- **Rationale**: its Bedrock extension handles `Converse` and sets `gen_ai.system=aws.bedrock`,
  `gen_ai.operation.name=chat`, `gen_ai.request.model`, `gen_ai.request.max_tokens`, `gen_ai.usage.input_tokens`,
  `gen_ai.usage.output_tokens`, `gen_ai.response.finish_reasons`, and the `gen_ai.client.token.usage` /
  `gen_ai.client.operation.duration` metrics. Agent and tool structure only QuickRead knows.

## R5. Transaction Search in IaC

- **Decision**: `aws_cloudwatch_log_resource_policy` (X-Ray may write `aws/spans` and
  `/aws/application-signals/data`) + `aws_xray_trace_segment_destination { destination = "CloudWatchLogs" }`.
- **Rationale**: both resources exist in hashicorp/aws 6.74 (checked with `tofu providers schema`); they are
  the two API calls the CloudWatch docs list.

## R6. Bedrock model invocation logging

- **Decision**: `aws_bedrock_model_invocation_logging_configuration`, text only, to a 30-day log group, with a
  `quickread-bedrock-logging` role trusted by `bedrock.amazonaws.com` for this account.
- **Risk**: Bedrock checks the role when the setting is saved; IAM propagation can make the first apply fail
  once. A re-run of the deploy fixes it (noted in the PR). The setting is account+region wide.

## R7. EMF and Lambda JSON logs

- **Decision**: print EMF lines with `print()`; Lambda native JSON logs for `logging`.
- **Rationale**: Lambda docs: "if you use the print method ... Lambda captures these outputs as plain text, even
  if you configure your function's logging format as JSON", so the EMF line stays a raw JSON object that
  CloudWatch turns into metrics. Python `logging` lines become JSON with `timestamp`, `level`, `message`,
  `requestId`.

## R8. Linters

- **Python**: ruff (lint `E,F,W,I,B,UP,S`, format, line length 130; `E501` left to the formatter) and mypy
  (`ignore_missing_imports`); baseline 2 mypy errors and a handful of real lint findings, fixed in this PR.
- **Web**: `typescript-eslint` 8.74 declares `typescript >=4.8.4 <6.1.0`; the web uses TypeScript 7, so
  **oxlint** (with react, typescript and import plugins) replaces ESLint. Baseline: one warning
  (`react/set-state-in-effect`, a deliberate loading reset), disabled inline with the reason.
- **Infra**: `tofu fmt`/`validate`/`test` (existing), tflint 0.66 with `tflint-ruleset-aws` 0.47.0 (clean
  baseline), checkov 3 (19 baseline findings, one fixed by this feature (Lambda X-Ray), the rest skipped in
  `.checkov.yaml` with reasons).
- **Shell**: shellcheck 0.11 (clean baseline on `scripts/`).

## R9. AgentCore Evaluations (Story 5, later)

- hashicorp/aws 6.74 has `aws_bedrockagentcore_evaluator` (LLM-as-judge or Lambda code-based) and
  `aws_bedrockagentcore_online_evaluation_config` (CloudWatch log groups + service names, sampling %, filters).
- Docs list supported frameworks (Strands, LangGraph, OpenAI Agents, …) with specific instrumentation scopes
  plus a generic option; whether hand-made GenAI spans qualify is unconfirmed, and region availability for
  eu-central-1 was not stated on the pages read. Hence later phase, with a live spike first.

## R10. Live judge

- Keep Amazon Nova Pro (`eu.amazon.nova-pro-v1:0`) through Converse with a forced tool call, as `evals/live.py`
  already does. Bedrock Evaluations jobs are asynchronous (minutes, S3 in/out) and suit a scheduled report,
  not a per-merge gate: Story 5.

## R11. Monthly cost estimate (FR-022, list prices from memory, not checked against the AWS calculator)

| item | volume | estimate |
|---|---|---|
| Custom metrics | 8 `QuickRead` + 11 `QuickRead/Evals`; 10 are free | ~2.70 USD |
| Alarms | 5 standard (10 free) | 0-0.50 USD |
| Dashboard | 1 (3 free) | 0 USD |
| Spans (Transaction Search, logs ingestion) and invocation logs | a few MB a month | < 0.10 USD |
| X-Ray / Application Signals | a few hundred requests a day | < 0.50 USD |
| **Infrastructure total** | | **~1-4 USD** |
| Live golden run | ~400k input + 50k output tokens on Nova 2 Lite, small judge calls on Nova Pro | ~0.30 USD per run |

So the < 5 USD target holds for the infrastructure plus a handful of live runs; with `LIVE_EVALS=true` and many
merges a month the evals dominate. That is why the CI job is opt-in, and the existing monthly budget alert stays
the backstop. Verify in Cost Explorer (tag `Project=quickread`) a month after the deploy.
