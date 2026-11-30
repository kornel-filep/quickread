"""Claude models through the Anthropic API (specs/013-claude-provider), behind the Bedrock Converse shapes the agents
and the judge already use, so a model id is the only switch. Nova on Bedrock stays the default everywhere.

`converse(**kw)` takes the Converse request (modelId, system, messages, inferenceConfig, toolConfig) and returns the
Converse response (output.message, stopReason, usage). Each assistant message also keeps Claude's own content blocks
under "anthropic_content", and they go back unchanged on the next turn: thinking blocks must not be edited or dropped.
The SDK writes its own OpenTelemetry span per request (metadata only, no prompts) through ADOT's tracer provider.
A Converse `cachePoint` block (agents.cached, specs/022-prompt-caching) becomes Claude's `cache_control` marker on the
block before it, and Claude's cache counts come back under the Converse usage names.
"""

import json
import os

import boto3

PREFIX = "claude-"  # Anthropic API model ids; Bedrock ids ("eu.anthropic.claude-...") never start with it
# Server-side refusal fallback (on these models a declined request is retried on another model in the same call).
FALLBACK_MODELS = ("claude-opus-5-5", "claude-sonnet-5-5", "claude-fable-5-2")
MIN_MAX_TOKENS = 16000  # thinking counts against max_tokens; 16k still fits a non-streaming request
CACHE_CONTROL = {"type": "ephemeral"}  # the 5-minute cache, Claude's default
_client = None


def is_claude(model_id):
    return model_id.startswith(PREFIX)


def api_key():
    """ANTHROPIC_API_KEY, else the Secrets Manager secret ANTHROPIC_SECRET_ID (default quickread/anthropic, the key as
    the plain secret string)."""
    key = os.environ.get("ANTHROPIC_API_KEY")
    if key:
        return key
    secret_id = os.environ.get("ANTHROPIC_SECRET_ID", "quickread/anthropic")
    return boto3.client("secretsmanager").get_secret_value(SecretId=secret_id)["SecretString"].strip()


def client():
    global _client
    if _client is None:
        import anthropic  # the AgentCore zip and the evals have it; the Lambda zip does not (pyproject.toml)

        _client = anthropic.Anthropic(api_key=api_key(), timeout=300)  # the SDK retries 429/5xx twice
    return _client


def _block(b):
    if "text" in b:
        return {"type": "text", "text": b["text"]}
    if "toolUse" in b:
        u = b["toolUse"]
        return {"type": "tool_use", "id": u["toolUseId"], "name": u["name"], "input": u["input"]}
    if "toolResult" in b:
        r = b["toolResult"]
        text = "".join(c["text"] if "text" in c else json.dumps(c) for c in r["content"])
        return {"type": "tool_result", "tool_use_id": r["toolUseId"], "content": text, "is_error": r.get("status") == "error"}
    raise ValueError(f"unsupported content block {sorted(b)}")


def _blocks(content):
    out = []
    for b in content:
        if "cachePoint" not in b:
            out.append(_block(b))
        elif out:  # marks the block before it
            out[-1] = {**out[-1], "cache_control": CACHE_CONTROL}
    return out


def _message(m):
    return {"role": m["role"], "content": m.get("anthropic_content") or _blocks(m["content"])}


def request(modelId, messages, system=(), inferenceConfig=None, toolConfig=None):
    """Converse request -> Messages API arguments. temperature is dropped (current Claude models reject it) and a
    forced toolChoice becomes auto (they reject forced tool use too; the prompts already name the tool)."""
    args = {
        "model": modelId,
        "max_tokens": max((inferenceConfig or {}).get("maxTokens", 0), MIN_MAX_TOKENS),
        "messages": [_message(m) for m in messages],
    }
    if system:
        text = "\n\n".join(s["text"] for s in system if "text" in s)
        marked = any("cachePoint" in s for s in system)
        args["system"] = [{"type": "text", "text": text, "cache_control": CACHE_CONTROL}] if marked else text
    if toolConfig:
        args["tools"] = [
            {
                "name": t["toolSpec"]["name"],
                "description": t["toolSpec"]["description"],
                "input_schema": t["toolSpec"]["inputSchema"]["json"],
            }
            for t in toolConfig["tools"]
        ]
    if modelId in FALLBACK_MODELS:
        args |= {"betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default"}
    return args


def response(raw):
    """Messages API response (dict) -> Converse response."""
    content = []
    for b in raw["content"]:
        if b["type"] == "text":
            content.append({"text": b["text"]})
        elif b["type"] == "tool_use":
            content.append({"toolUse": {"toolUseId": b["id"], "name": b["name"], "input": b["input"]}})
    usage = raw.get("usage") or {}
    return {
        "output": {"message": {"role": "assistant", "content": content, "anthropic_content": raw["content"]}},
        "stopReason": raw["stop_reason"],  # end_turn / tool_use pass through; max_tokens, refusal, ... end the run
        "usage": {  # input_tokens leaves the cached tokens out, as Bedrock's inputTokens does
            "inputTokens": usage.get("input_tokens") or 0,
            "outputTokens": usage.get("output_tokens") or 0,
            "cacheReadInputTokens": usage.get("cache_read_input_tokens") or 0,
            "cacheWriteInputTokens": usage.get("cache_creation_input_tokens") or 0,
        },
    }


def converse(**kw):
    return response(client().beta.messages.create(**request(**kw)).to_dict())
