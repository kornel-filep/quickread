# Research: Bedrock Guardrails for the agents

## R1. ApplyGuardrail, not guardrailConfig on Converse

- **Decision**: call `bedrock-runtime.apply_guardrail` from the agent code.
- **Rationale**: Converse guardrails evaluate the request messages as a whole (one injected candidate among 40
  would block the whole digest), and "the prompt attack filter does not evaluate tool results" (AWS docs), so
  `read_article` output would be unscreened. Grounding on Converse checks the model's text response, but
  QuickRead's summaries arrive as `submit_digest` tool input. ApplyGuardrail is model-independent and works per
  text.
- **Alternatives**: Converse `guardrailConfig` with `guardContent` blocks (all-or-nothing, misses tool output);
  AgentCore Policy (governs tool calls, not text content).

## R2. Prompt-attack screening input shape

- **Decision**: `source="INPUT"`, one unqualified text block per item (title + excerpt, or article text).
- **Rationale**: blocks qualified only as `grounding_source`/`query` are excluded from other policies; plain
  blocks are evaluated by the content filters, including PROMPT_ATTACK. Prompt attack is an input-only filter;
  output strength `NONE`.
- **Unverified live**: AWS documents the filter for user input; how well it catches *indirect* injection in a
  document is exactly what the new eval rows measure.

## R3. Contextual grounding shape

- **Decision**: `source="OUTPUT"`, blocks: article text (`grounding_source`), a fixed query (`query`), summary
  (`guard_content`). Only the GROUNDING filter, threshold 0.7. Read the score from
  `assessments[].contextualGroundingPolicy.filters[type=GROUNDING]`; `action == "GUARDRAIL_INTERVENED"` means
  below threshold. `outputScope="FULL"` so the score is returned also when it passes (for the eval).
- **Limits**: 100,000 chars source, 1,000 query, 5,000 response; QuickRead's are 8,000+1,000 / 40 / 600.
- **Relevance**: not configured; the query is always "summarize this article", so it would carry no signal.
- **Threshold**: AWS: "a threshold of 0.7 for grounding and relevance is a reasonable starting point" (Standard
  tier). Tuned from the eval's reference/unfaithful scores.

## R4. Tier and region

- **Decision**: content policy `tier_config { tier_name = "STANDARD" }`, `cross_region_config` with
  `eu.guardrail.v1:0` (source eu-central-1 routes to eu-central-1, eu-west-1, eu-west-3, eu-north-1). The
  guardrail is created in `var.bedrock_region` (the region the agents call, same default as `var.region`).
- **Rationale**: Standard is "more robust" for prompt attacks, and only Standard grounding "supports responses
  that include reasoning or conversational content". "No additional cost for using cross-Region inferencing."
- **IAM**: ApplyGuardrail on the guardrail ARN plus the profile ARN in each destination region; the deploy role
  needs create/update/delete/get/list on `guardrail/*` and the source-region profile.

## R5. Fail closed

- **Decision**: guardrail exceptions propagate. Digest: `main.handle` returns an error and the daily Lambda
  sends the keyword-list fallback (no model reads unscreened text). Chat: the usual failure reply. botocore's
  default retries absorb throttling.

## R6. Cost (eu-central-1 list prices, text unit = 1,000 chars)

Content filters (prompt attack) $0.15 / 1k units; contextual grounding $0.10 / 1k units. Daily: ~40 candidate
units + ≤80 read units ≈ 120 screening units; grounding ≈ 15 summaries × (1-9 source units) ≈ 150 units. About
9k units/month → roughly $1/month. Live eval run: ~100 screening + ~40 grounding calls, well under $0.05.

## R7. Draft version

- **Decision**: apply the guardrail's working draft (`version` attribute = `DRAFT`).
- **Rationale**: a version resource does not re-publish on change; for one user the draft is what was last
  applied by OpenTofu anyway. shortcut noted in `infra/main.tf`.
