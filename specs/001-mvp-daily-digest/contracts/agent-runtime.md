# Contract: AgentCore Runtime entrypoint (`main.py`)

Invoked with `bedrock-agentcore:InvokeAgentRuntime`, JSON payload, JSON response.

## Digest agent

Request:
```json
{"agent": "digest",
 "topics": [{"name": "Rust", "category": "Technology", "kind": "interest", "keywords": ["rust"], "weight": 2}],
 "candidates": [{"url": "https://...", "title": "...", "source": "...", "published": "2026-11-26T05:00:00Z", "excerpt": "..."}]}
```
Response (success): `{"digest": {"intro": "...", "items": [{"url": "...", "summary": "...", "reason": "...", "topic": "Rust"}]}}`
Response (no valid digest): `{"digest": null, "error": "..."}`

Both digest responses also carry `"blocked": [url]` and `"ungrounded": n` (guardrail, specs/007-bedrock-guardrails).

## Podcast agent

Request: `{"agent": "podcast", "items": [digest items with "topic"], "topics": [...]}` (specs/008-podcast-deep-dive).
Response: `{"podcast": {...} | null, "error": "..." (only when null), "ungrounded": n, "attempts": [...],
"read": [url read in full], "blocked": [url the guardrail withheld]}`.

## Topics agent

Request: `{"agent": "topics", "message": "no more crypto"}` (the AgentCore session id carries the
conversation).
Response: `{"reply": "..."}`

Errors in any agent return `{"error": "..."}` with no stack trace.

Every response also carries `"usage": {"tokens": {model: {"in", "out"}}, "guardrail_units": {kind: n}, "cost_usd": x}`:
what that request spent (specs/017-pr-agent-stacks; `quickread/metering.py`).
