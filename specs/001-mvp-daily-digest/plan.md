# Implementation Plan: QuickRead MVP daily digest

**Branch**: `claude/project-thread-qge5sr` | **Date**: 2026-11-26 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/001-mvp-daily-digest/spec.md`

## Summary

A scheduled Lambda collects RSS/Atom items, drops non-English, already-sent and non-interest
items, ranks the rest by topic keywords, and sends the top 40 to a digest agent. The agent and a
topics agent run in one Bedrock AgentCore Runtime, each a small Claude tool-use loop on Amazon
Bedrock. The digest agent can read candidate articles and must submit a digest that passes
validation; the daily Lambda validates again, stores the digest in DynamoDB and emails it with
SES. A second Lambda behind a Function URL serves a password-protected web view (digests, topics
with history, chat with the topics agent). Everything is defined in OpenTofu. One `make check`
runs unit tests, offline evals and `tofu validate`; `make eval-live` runs the agents against real
models.

## Technical Context

**Language/Version**: Python 3.13 (Lambda `python3.13`, AgentCore `PYTHON_3_13`)

**Primary Dependencies**: `anthropic[bedrock]` (Claude on Bedrock via `AnthropicBedrockMantle`),
`bedrock-agentcore` (Runtime HTTP contract), `feedparser` (RSS/Atom), `boto3` (AWS APIs). Dev:
`pytest`, `moto`.

**Storage**: one DynamoDB table (on-demand) for topics, topic history, digests and sent markers.

**Testing**: pytest with moto for DynamoDB/SES/Secrets Manager; a fake model client for the agent
loops; offline evals as a script with pass bars; `tofu validate`.

**Target Platform**: AWS eu-central-1 (configurable): Lambda, EventBridge Scheduler, DynamoDB,
SES, Secrets Manager, S3 (code package), Bedrock AgentCore Runtime, Bedrock.

**Project Type**: serverless backend with a server-rendered web view.

**Performance Goals**: one daily run under 15 minutes (Lambda limit); web pages render in under
2 seconds excluding the agent reply.

**Constraints**: idle cost near zero; English only; single user; no secrets in code or state
files committed.

**Scale/Scope**: one user, ~10 feeds, a few hundred items a day, 40 candidates, up to 15 picks.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Status | How |
|---|---|---|
| I. Spec-driven changes | Pass | This spec, plan and tasks ship in the same PR as the code. |
| II. Smallest complete change | Pass | One Python package, one table, one runtime for both agents, stdlib for HTML/HTTP/email rendering; new dependencies justified below. |
| III. Serverless-first | Pass | Lambda, Scheduler, DynamoDB on-demand, AgentCore Runtime; no server. Step Functions not used (see Complexity). |
| IV. OpenTofu | Pass | All resources in `infra/`; state in an S3 backend bootstrapped once (documented in quickstart); `*.tfvars` gitignored. |
| V. Safety and tests | Pass | Validation of fetched content, model output and chat input; history + transactional writes for topics; Secrets Manager for the web password; least-privilege IAM per function; tests for every parser, filter, ranker, validator and store operation. |
| Product: English only, single user, chat-edited topics, SES email | Pass | FR-003, FR-017, FR-013 to FR-016, FR-010. |

Re-check after design: still passes. Deviations are listed in Complexity Tracking.

## Project Structure

### Documentation (this feature)

```text
specs/001-mvp-daily-digest/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   ├── agent-runtime.md   # payloads of the AgentCore entrypoint
│   └── web.md             # routes of the web view
└── tasks.md
```

### Source Code (repository root)

```text
quickread/              # one package, shipped to both Lambdas and the AgentCore Runtime
├── collect.py          # fetch feeds, parse, normalise links, English filter, dedupe
├── rank.py             # non-interest hard filter and keyword ranking
├── topics.py           # topic catalogue: CRUD, history, undo (DynamoDB transactions)
├── digest.py           # digest validation, fallback, email rendering, storage, sending
├── agents.py           # tool-use loop, digest agent, topics agent, prompts
├── daily.py            # Lambda: the daily run
└── web.py              # Lambda: the web view
main.py                 # AgentCore Runtime entrypoint (dispatches to the two agents)
tests/                  # pytest, offline
evals/
├── data/               # labelled articles, topic scenarios, adversarial digests, live scenarios
├── offline.py          # scored offline evals, exits non-zero below a bar
└── live.py             # same scenarios against Bedrock (needs credentials)
infra/                  # OpenTofu root module
scripts/build.sh        # builds the Lambda and AgentCore zips
Makefile                # check, eval-live, build
```

**Structure Decision**: a single Python package with flat modules. Both Lambdas and the runtime
import from it, so there is one place for validation and filtering logic.

## Complexity Tracking

| Choice | Why needed | Simpler alternative rejected because |
|---|---|---|
| Dependency `anthropic[bedrock]` | Calls Claude on Bedrock with SigV4, typed responses, retries. | Raw HTTP with SigV4 is more code to own and test. |
| Dependency `bedrock-agentcore` | Implements the Runtime contract (`/invocations`, `/ping`, sessions). | Hand-written server is more code; the owner chose AgentCore for the agentic part. |
| Dependency `feedparser` | RSS and Atom variants, encodings, dates, broken feeds. | Stdlib XML would need per-format handling and is unsafe on hostile XML. |
| Dev dependency `moto` | Exercises real boto3 calls (transactions, conditions, SES) offline. | Hand-written fakes would test the fakes, not the DynamoDB conditions. |
| AgentCore Runtime instead of running the agents inside Lambda | Owner preference (plan doc), session isolation for chat, traces for later AgentCore Evaluations. | Inline Lambda is fewer moving parts; kept as fallback if Runtime causes friction. |
| Hand-written tool loop (~30 lines) instead of the SDK's beta tool runner | The topics chat needs the full message history (including thinking blocks) across turns, which the runner does not expose. | Runner would need private attributes. |
| No Step Functions | One Lambda finishes the whole run in minutes. | Step Functions adds a state machine to define, test and pay for with no gain at this size. |
| Password + signed cookie instead of Cognito | One user; a 32-character generated password in Secrets Manager is not guessable. | Cognito hosted UI + JWT authorizer is several resources and a redirect flow; planned later with MFA. |
| Lambda Function URL instead of API Gateway + CloudFront | One HTML-serving function, HTTPS by default. | API Gateway/CloudFront/WAF add cost and config without a need yet. |
