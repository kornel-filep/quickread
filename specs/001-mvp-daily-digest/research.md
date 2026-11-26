# Research: QuickRead MVP

Facts checked on 2026-11-26. Items marked *verify at deploy* could not be checked without AWS
credentials.

## R1. Calling Claude from AWS

- **Decision**: `anthropic[bedrock]` with `AnthropicBedrockMantle(aws_region=...)`, model
  `anthropic.claude-opus-5-5` (configurable through `MODEL_ID`), adaptive thinking with
  `output_config.effort = "medium"`. IAM action `bedrock-mantle:CreateInference` plus
  `bedrock:InvokeModel*`.
- **Rationale**: Mantle is the Messages-API endpoint of Bedrock; the SDK signs with SigV4 using
  the runtime's role. Opus 5.5 is the current default model and costs $4/$20 per MTok on the
  first-party price list (Bedrock prices may differ).
- **Alternatives**: legacy `AnthropicBedrock` (InvokeModel path, older surface); Strands Agents
  (larger dependency tree, not needed for two small tool loops).
- *Verify at deploy*: that the Mantle endpoint and the model are enabled in the chosen region
  (`BEDROCK_REGION`, default eu-central-1).

## R2. Hosting the agents

- **Decision**: one AgentCore Runtime, direct code deployment (zip in S3, arm64 wheels built with
  `uv pip install --python-platform aarch64-manylinux2014 --python-version 3.13 --only-binary=:all:`),
  `entry_point = ["main.py"]`, `runtime = "PYTHON_3_13"`, `network_mode = "PUBLIC"`. The payload's
  `agent` field picks the digest or topics agent.
- **Rationale**: AWS provider 6.74 has `aws_bedrockagentcore_agent_runtime` with
  `code_configuration`, so no container build is needed. Zip limit is 250 MB.
- **Alternatives**: container image in ECR (needs Docker buildx for arm64 on the deploy machine);
  two runtimes (twice the infra for no isolation benefit with one user).
- *Verify at deploy*: invocation from Lambda with `bedrock-agentcore:InvokeAgentRuntime` on the
  runtime ARN and `runtime_arn/*` (endpoint qualifier).

## R3. Topic-chat memory

- **Decision**: keep the chat's message list in the runtime process, keyed by the AgentCore
  session id that the web view derives from the sign-in session.
- **Rationale**: a Runtime session keeps the same microVM for its lifetime, so the history
  survives between turns; the catalogue itself is in DynamoDB, so losing chat history loses
  nothing that matters.
- **Alternatives**: AgentCore Memory (planned for learned preferences, phase 2 of the plan).

## R4. Selection without embeddings

- **Decision**: keyword match (word boundaries, case-insensitive) of topic keywords against title
  and excerpt. Title hits count double. Score = sum over matching interest topics of
  `weight × hit`. Any non-interest keyword hit removes the item. Ties go to the newer item.
- **Rationale**: deterministic, explainable, testable offline, zero cost. The topics agent writes
  the keywords, so coverage is in its hands; the labelled eval set measures precision.
- **Alternatives**: Titan embeddings (plan section 2): better recall, but adds a model call per
  item and is hard to evaluate offline. Revisit when the eval set shows keyword misses.

## R5. English filter

- **Decision**: share of common English function words among the words of title + excerpt must be
  at least 8% (texts under 6 words: keep if ASCII-only).
- **Rationale**: no dependency, good enough for feeds that are already chosen as English; it
  catches the occasional German, Spanish or Hungarian item. Tested with examples.
- **Alternatives**: `langdetect`/`lingua` (dependencies with large models).

## R6. Web sign-in

- **Decision**: one generated 32-character password in Secrets Manager (with a separate random
  cookie key); session cookie `exp.hmac` signed with HMAC-SHA256, `HttpOnly; Secure;
  SameSite=Strict`, 7-day expiry; constant-time comparisons.
- **Rationale**: one user; strict SameSite blocks cross-site form posts (CSRF) without tokens.
- **Alternatives**: Cognito + MFA (plan section 7), later.

## R7. Scheduling and idempotency

- **Decision**: EventBridge Scheduler cron `0 7 * * ? *` in `Europe/Budapest`, retries off. The
  daily run writes the day's digest with a condition (`attribute_not_exists`) before sending, so a
  repeat invocation on the same day sends nothing.

## R8. Fetching untrusted content

- **Decision**: stdlib `urllib` with 10 s timeout and 2 MB cap, http/https only, public addresses only (checked on every redirect too); HTML reduced to
  text with stdlib `HTMLParser` (script/style dropped). The agent's `read_article` tool accepts
  only URLs from the candidate list and at most 10 reads per run.

## R9. OpenTofu offline

- **Decision**: providers `hashicorp/aws ~> 6.74` and `hashicorp/random ~> 3.9`. The cloud
  sandbox reaches releases.hashicorp.com but not the registry, so `make check` runs `tofu validate`
  only when `tofu init` succeeds and says so when it skips.
