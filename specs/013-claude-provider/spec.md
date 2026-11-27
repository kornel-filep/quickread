# Feature Specification: Claude as an optional model

**Feature Branch**: `claude/project-thread-pxxpp5` | **Created**: 2026-11-27 | **Status**: Draft

**Input**: Kornel: "Lets add functionality to the app which allows the use of Anthropic API to call claude. I have
this current sub and AFAIK we have API credits included which could be used for this. Don't switch over the app to
use Anthropic, keep it with Nova." His Max plan includes monthly Anthropic API credit (claimed in the Claude Console).

**Today**: every model call goes to Amazon Bedrock with Converse: the agents use `MODEL_ID` (Nova 2 Lite), the judge
uses `JUDGE_MODEL_ID` (Nova Pro). Claude on Bedrock was refused for this account, so Claude has to come from the
Anthropic API directly.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Score the golden set with a Claude judge (Priority: P1)

Kornel runs the live evals with Claude as the judge (for example `--judge claude-sonnet-5-5`) while the agents stay
on Nova, and gets the usual report with the judge's id in it.

**Why this priority**: a judge from another model family is the most useful first use of Claude, and the separate
QA dashboard will pick the judge per eval run.

**Independent Test**: `make eval-live ARGS="--judge claude-sonnet-5-5"` with an API key prints `judge=claude-sonnet-5-5`
and writes a report whose `judge` field is that id.

**Acceptance Scenarios**:

1. **Given** an API key in Secrets Manager or `ANTHROPIC_API_KEY`, **When** the live evals run with a Claude judge,
   **Then** the judge's calls go to the Anthropic API and the agents' calls still go to Bedrock.
2. **Given** the same id for model and judge, **When** the live evals start, **Then** they stop with an error (the
   judge must differ from the model under test).

### User Story 2 - A/B the agents on Claude (Priority: P1)

Kornel runs the live evals with the agents on Claude (`--model claude-haiku-5-5`) and compares the report with a Nova
run in the quality ledger.

**Independent Test**: the report's `model` field is the Claude id; tool use (read_article, submit_digest, topic
tools) works end to end with a fake Anthropic client in tests.

### User Story 3 - Production stays on Nova, switchable by config (Priority: P2)

Nothing changes for the daily digest unless `model_id` in the OpenTofu variables is set to a Claude id; then the
AgentCore runtime uses Claude with the same prompts, tools, guardrail and validation.

**Independent Test**: plan test: the runtime keeps `MODEL_ID = eu.amazon.nova-2-lite-v1:0` by default and its role
can read only the `quickread/anthropic` secret.

### Edge Cases

- No key anywhere: the first Claude call fails with a clear error; Nova runs never look for a key.
- Claude declines a request (refusal): on models with server-side fallback the API retries on another model in the
  same call; otherwise the agent run ends like any early stop (fallback digest).
- Thinking blocks in Claude's replies are passed back unchanged on the next turn of a tool loop.
- Claude rejects `temperature` and forced tool choice: the adapter drops `temperature` and turns a forced tool choice
  into auto (the judge prompt already names the tool).

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: A model id starting with `claude-` MUST be called through the Anthropic API; every other id MUST keep
  going to Bedrock Converse, with no change in behaviour.
- **FR-002**: The agents (`MODEL_ID`) and the judge (`JUDGE_MODEL_ID`) MUST accept Claude ids; the defaults stay Nova.
- **FR-003**: The API key MUST come from `ANTHROPIC_API_KEY` or the Secrets Manager secret `quickread/anthropic`
  (`ANTHROPIC_SECRET_ID`), never from code, config files, logs or spans.
- **FR-004**: `evals/live.py` MUST take `--model` and `--judge` to choose the models for one run, MUST refuse equal
  ids, and MUST record both in its report (and so in the quality ledger).
- **FR-005**: Agent spans MUST name the provider (`anthropic` or `aws.bedrock`); each Claude request MUST be traced
  (the SDK's own OpenTelemetry span through the registered ADOT provider, metadata only).
- **FR-006**: Guardrail screening and grounding checks MUST keep running on Bedrock whichever model writes.
- **FR-007**: OpenTofu MUST create the `quickread/anthropic` secret (no value) and let only the AgentCore runtime role
  read it.

### Key Entities

- **Model id**: `eu.amazon.nova-2-lite-v1:0` (Bedrock) or `claude-sonnet-5-5` / `claude-haiku-5-5` / ... (Anthropic).
- **quickread/anthropic**: secret holding the Anthropic API key as a plain string. Kornel sets its value.

## Success Criteria *(mandatory)*

- **SC-001**: With default settings, the daily run, the offline evals and the live evals behave exactly as before.
- **SC-002**: A live eval run with a Claude judge or Claude agents completes and is comparable in the quality ledger.
- **SC-003**: No secret value appears in the repository, OpenTofu state, logs or spans.

## Assumptions

- Kornel creates the API key in the Console organization that receives his Max plan's API credit and stores it with
  one CLI command (documented in infra/README.md); that is a one-time bootstrap, like the state bucket.
- The daily live-judge Lambda stays on Bedrock: the Anthropic SDK brings its own OpenTelemetry API, which must not
  ship in the Lambda zip (it would shadow the ADOT layer). Live evals and the runtime have the SDK.
- No Claude-specific golden cases: prompts, tools, ranking and validation do not change and the default model stays
  Nova, so the offline evals are unaffected. Live Claude scores are unverified until Kornel runs them with a key.
- Effort and thinking use each Claude model's defaults.
