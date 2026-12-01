# Contract: the AgentCore recommendation calls (bedrock-agentcore data plane, botocore 1.44.12)

## StartRecommendation

```python
client.start_recommendation(
    name="quickread_digest_3f9c0a1b2c4d",  # quickread_<agent>_<12 hex>, unique per call
    type="SYSTEM_PROMPT_RECOMMENDATION",
    recommendationConfig={
        "systemPromptRecommendationConfig": {
            "systemPrompt": {"text": prompt},  # the run's prompt for the agent, 1 to 20,000 characters
            "agentTraces": {"sessionSpans": spans},  # 1 to 20,000 span documents (below)
            "evaluationConfig": {"evaluators": [{"evaluatorArn": arn}]},  # exactly one (research R4)
        }
    },
)  # -> {"recommendationId", "recommendationArn", "status", ...}
```

`spans`: `agentcore.documents(session)` of specs/023 (contracts/agentcore-input.md there) for each of the agent's
sessions, in capture order, concatenated. Every span carries `session.id`, so AWS can tell the conversations apart.

## GetRecommendation

```python
client.get_recommendation(recommendationId=rid)
# -> status PENDING | IN_PROGRESS | COMPLETED | FAILED | DELETING, and when COMPLETED:
#    recommendationResult.systemPromptRecommendationResult.{recommendedSystemPrompt, explanation, errorCode, errorMessage}
```

Polled every 15 seconds until `COMPLETED` or `FAILED`, or until 20 minutes after the start (research R5). `DELETING`
counts as failed ("deleted before it finished").

## Errors

Any exception from either call (`ValidationException`, `AccessDeniedException`, `ServiceQuotaExceededException` for
the concurrent-recommendation quota, `ThrottlingException` after botocore's standard retries, `ResourceNotFoundException`,
`InternalServerException`, a read timeout) becomes the block's `error` as `<Code>: <message>` (at most 300 characters)
and ends polling. The run continues.

## Permissions (QA build role, research R7)

- `bedrock-agentcore:StartRecommendation` on `*` (no resource type in the service authorization reference).
- `bedrock-agentcore:GetRecommendation` on `arn:aws:bedrock-agentcore:eu-central-1:<account>:recommendation/*`.
- Already there from specs/023: `bedrock-agentcore:Evaluate` on `*`.
