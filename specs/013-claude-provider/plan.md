# Implementation Plan: Claude as an optional model

**Branch**: `claude/project-thread-pxxpp5` | **Date**: 2026-11-27 | **Spec**: [spec.md](spec.md)

## Summary

One adapter module, `quickread/claude.py`, turns a Bedrock Converse request into an Anthropic Messages request and the
answer back into the Converse shape. `agents.converse(llm, **kw)` sends `claude-*` ids there and everything else to
the Bedrock client as today, so the agent loop, the judge, tools, guardrail and validation are untouched. Live evals
get `--model/--judge`; OpenTofu adds an empty `quickread/anthropic` secret readable by the runtime role.

## Technical Context

Python 3.13, boto3, new dependency `anthropic` (official SDK, >=2.14) in the `agent` uv group only. OpenTofu.

## Constitution Check

- I Spec-driven: this spec, plan and tasks.
- II Smallest change: no provider interface or registry; the model id prefix is the switch and the Converse shape
  stays the one internal format (~90-line adapter). One new dependency, justified below.
- III Serverless: an HTTPS API call from the existing runtime and eval runner; no new service.
- IV OpenTofu: the secret and one IAM statement. Its value is set once by Kornel (documented), never in state.
- V Safety: key only in Secrets Manager or the environment, read by one role; nothing logs it. Untrusted article
  text still goes through the Bedrock guardrail and `digest.validate`. Tests for request/response translation,
  thinking-block replay, routing, the key lookup and the eval flags.
- VI Observability: the SDK traces each request (`anthropic.messages.create`, GenAI attributes, metadata only)
  through ADOT's provider, nested under our `invoke_agent` span, whose provider attribute now follows the model.
  No new metric or alarm (no new outcome). No golden-case change: behaviour with the default model is identical.

## Design

1. `quickread/claude.py`: `is_claude`, `api_key` (env, else secret), cached `client()` (lazy SDK import),
   `request` (system, messages, tools, max_tokens >= 16000; drop temperature and forced toolChoice; refusal fallback
   on Opus/Sonnet 5.5 and Fable 5.2), `response` (text/tool_use blocks, stop reason, usage; raw content kept under
   `anthropic_content` and replayed verbatim), `converse`.
2. `agents.converse(llm, **kw)`; `agents.run` and `judge.verdicts` call it. Span `gen_ai.system`/`provider.name`
   from the id.
3. `evals/live.py`: `--model`, `--judge` set `agents.MODEL`/`judge.JUDGE_MODEL`; refuse equal; build the Claude
   client before moto starts (moto would intercept the Secrets Manager read).
4. Infra: `aws_secretsmanager_secret.anthropic`; runtime role `GetSecretValue` on it; plan test; README bootstrap
   command. Contracts: telemetry (provider attribute, SDK span) and evals (flags).

## Complexity Tracking

| Addition | Why | Simpler option rejected |
|---|---|---|
| `anthropic` SDK | official client: retries, typed errors, OpenTelemetry spans, beta params | raw urllib: we would own retries, error mapping and tracing |
| SDK only in the `agent` group | it requires `opentelemetry-api`, which must not shadow the ADOT layer in the Lambda zip | excluding the package from the Lambda export: brittle, version skew with the layer |
