# Implementation Plan: Bedrock Guardrails for the agents

**Branch**: `claude/project-thread-x45vrz` | **Date**: 2026-11-26 | **Spec**: [spec.md](spec.md)

## Summary

One `aws_bedrock_guardrail` (Standard tier, EU guardrail profile) with a PROMPT_ATTACK input filter and a
GROUNDING contextual-grounding filter. The agent runtime calls it through the standalone `ApplyGuardrail` API
(on the `bedrock-runtime` client it already has), not through `guardrailConfig` on `Converse`, so it can:
screen each candidate separately (one bad article must not block the whole digest), screen tool output
(`read_article`, which Converse guardrails do not evaluate), and ground each summary submitted through the
`submit_digest` tool (tool input is not a model text response, so Converse grounding cannot see it). A new
module `quickread/guard.py` holds the two calls; `agents.py` uses them in three places. `GUARDRAIL_ID` unset
means off, which is also the "before" switch for the evals.

## Technical Context

**Language/Version**: Python 3.13 (runtime and Lambdas), OpenTofu 1.12 with hashicorp/aws ~> 6.74

**Primary Dependencies**: boto3 (installed); no new dependency

**Storage**: none new

**Testing**: pytest with a fake `bedrock-runtime` client (`apply_guardrail` stub), moto as today; `tofu test`
with mocked providers; offline evals for golden integrity; live evals for the real scores

**Target Platform**: AgentCore Runtime (agents), Lambda (daily run metrics), eu-central-1

**Project Type**: serverless app + IaC

**Performance Goals**: screening adds at most ~15 s to a daily run (about 40 sequential calls); chat adds one
call per message

**Constraints**: fail closed (FR-008); no article or message text in logs/metrics (FR-013); cost under
$2/month (SC-005)

**Scale/Scope**: ~40 candidates, ≤10 reads, ≤15 summaries × ≤3 submits a day; a few chat messages a day

## Constitution Check

| Principle | Status |
|---|---|
| I. Spec-driven | This spec/plan/tasks, committed with the code. |
| II. Smallest change | One module (~50 lines), three call sites, no new dependency, no config beyond `GUARDRAIL_ID`/`GUARDRAIL_VERSION` env. Draft version instead of a version resource; thresholds as literals in OpenTofu. |
| III. Serverless | Managed, pay-per-call service; zero idle cost. |
| IV. OpenTofu | Guardrail, IAM, env vars, output, dashboard widget in `infra/`; deploy-role permissions in `infra/ci/` (applied by hand before merge, as for every new resource type). |
| V. Safety and tests | Adds validation at the two trust boundaries (fetched text, model output) and chat; fails closed; every new branch (screen, drop on last submit, read-only chat, eval scoring of blocked cases) gets a unit test. |
| VI. Observable and evaluated | ApplyGuardrail calls are traced by ADOT's botocore instrumentation (no manual span); `GuardrailBlocked`/`GuardrailUngrounded` EMF metrics + dashboard; new golden cases and live guardrail scores with bars. No alarm: a held-back article needs no action. |

Gate: PASS. Re-checked after design: PASS.

## Project Structure

```text
specs/007-bedrock-guardrails/   spec, plan, research, data-model, contracts/guardrail.md, quickstart, tasks
quickread/guard.py              enabled(), flagged(llm, text), grounding(llm, source, summary)
quickread/agents.py             screen candidates + read_article; grounding in submit_digest; read-only chat
quickread/daily.py              intro note + two EMF metrics from the runtime's answer
evals/golden/summaries.jsonl    4 new injection cases, `unfaithful` on 8+ cases
evals/golden/topic_chats.jsonl  `injection` marker on chat-008, chat-019
evals/golden.py                 integrity for the new fields
evals/live.py                   guardrail section + blocked-case scoring + guardrail id in the report
infra/main.tf                   aws_bedrock_guardrail, runtime env + IAM
infra/observability.tf          dashboard widget
infra/outputs.tf                guardrail_id
infra/ci/main.tf                deploy role: guardrail management
infra/tests/plan.tftest.hcl     asserts filter, tier, env wiring
tests/test_guard.py, tests/test_agents.py, tests/test_daily.py, tests/test_evals.py
specs/006-observability-evals/contracts/{telemetry,evals}.md, data-model.md   new metrics, rows and fields
```

## Complexity Tracking

| Addition | Why | Simpler alternative rejected |
|---|---|---|
| `quickread/guard.py` module | Three call sites in `agents.py` plus the eval share the response parsing | Inline in `agents.py`: the eval would import agent internals; still small either way |
| Standard tier + cross-region profile | Standard is AWS's more robust prompt-attack detection and the only tier whose grounding accepts conversational text; no extra cost | Classic tier: weaker on exactly the demo's point |
