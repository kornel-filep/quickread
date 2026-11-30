# Contract: what QuickRead sends to AgentCore Evaluations

One `bedrock-agentcore` `Evaluate` request per (session, evaluator, batch of at most 10 targets), from the live eval
process, with the run's AWS credentials, in the region of the Bedrock client (`BEDROCK_REGION`, default
`eu-central-1`). Research R1-R3. Unverified live until the first QA run with AgentCore on; tests validate every request
against botocore's service model.

## Request

```json
{
  "evaluatorId": "Builtin.Faithfulness",
  "evaluationInput": {"sessionSpans": ["<span documents of one session>"]},
  "evaluationTarget": {"traceIds": ["<at most 10>"]},
  "evaluationReferenceInputs": [
    {"context": {"spanContext": {"sessionId": "eval-sum-001-3f2a9c1d7e4b"}},
     "assertions": [{"text": "The summary says that version 1.96 was released."}]},
    {"context": {"spanContext": {"sessionId": "eval-sum-001-3f2a9c1d7e4b", "traceId": "<last trace>"}},
     "expectedResponse": {"text": "Rust 1.96 is out. ..."}}
  ]
}
```

- `evaluationTarget`: `traceIds` for TRACE evaluators, `spanIds` (the `execute_tool` spans) for TOOL_CALL evaluators,
  absent for SESSION evaluators.
- `evaluationReferenceInputs`: only the ground truth the evaluator reads (data-model.md, Section plan): assertions for
  GoalSuccessRate, the expected response for Correctness; absent otherwise.

## Span documents

Shape of the SDK's `ADOTDocumentBuilder.build_span_document`:

```json
{
  "resource": {"attributes": {"service.name": "quickread-evals"}},
  "scope": {"name": "opentelemetry.instrumentation.quickread", "version": ""},
  "traceId": "<32 hex>", "spanId": "<16 hex>", "parentSpanId": "<16 hex> | null", "flags": 1,
  "name": "invoke_agent digest", "kind": "INTERNAL",
  "startTimeUnixNano": 1764525600000000000, "endTimeUnixNano": 1764525612000000000, "durationNano": 12000000000,
  "attributes": {"session.id": "eval-sum-001-3f2a9c1d7e4b", "gen_ai.operation.name": "invoke_agent", "...": "..."},
  "status": {"code": "UNSET"}
}
```

One trace per captured call; its spans:

| Span (`name`) | Parent | Attributes besides `session.id` and `gen_ai.operation.name` |
|---|---|---|
| `invoke_agent <agent>` | none | `gen_ai.agent.name`, `gen_ai.provider.name`, `gen_ai.request.model`, `gen_ai.task.input` and `agentcore.invocation.user_prompt` (the call's user message text), `gen_ai.task.output` and `agentcore.invocation.agent_response` (the answer, research R4) |
| `chat <model>` (one per model call, operation `chat`) | invoke_agent | `gen_ai.provider.name`, `gen_ai.request.model`, `gen_ai.system_instructions`, `gen_ai.input.messages`, `gen_ai.output.messages` |
| `execute_tool <tool>` (one per tool call) | invoke_agent | `gen_ai.tool.name`, `gen_ai.tool.call.id`, `gen_ai.tool.type` (`function`), `gen_ai.tool.call.arguments` (JSON), `gen_ai.tool.call.result` (text); status `ERROR` for an error result |

Message JSON (OpenTelemetry GenAI conventions), from Converse content blocks:

- system: `[{"type": "text", "content": "<system prompt>"}]`
- a `text` block: `{"type": "text", "content": "..."}`
- a `toolUse` block: `{"type": "tool_call", "id": "<toolUseId>", "name": "<tool>", "arguments": {...}}`
- a `toolResult` block: `{"type": "tool_call_response", "id": "<toolUseId>", "response": "<text>"}`, in a message of
  role `tool`
- `gen_ai.input.messages`: every message before the model call's answer, `[{"role": "user", "parts": [...]}, ...]`;
  `gen_ai.output.messages`: `[{"role": "assistant", "parts": [...], "finish_reason": "tool_call" | "stop"}]`

## Response read

Per result: `value`, `label`, `explanation`, `tokenUsage.inputTokens`, `tokenUsage.outputTokens`, `errorCode`,
`errorMessage`, `ignoredReferenceInputFields`. Anything else is ignored. A missing `evaluationResults` list counts as
an error for every target of the request.

## What never goes

Production conversations, telemetry or logs; secrets, cookies, passwords; the owner's real topics. Only the golden
cases' synthetic articles, topics and messages, and the agents' answers to them (FR-010).
