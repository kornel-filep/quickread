"""Direct OpenAI Chat Completions with the Converse shapes used by agents and judges."""

import json
import os
from functools import cache
from http.client import HTTPSConnection

import boto3

MODEL = "gpt-6-luna"


@cache
def api_key():
    key = os.getenv("OPENAI_API_KEY")
    if not key:
        secret = os.getenv("OPENAI_SECRET_ID", "quickread/openai")
        key = boto3.client("secretsmanager").get_secret_value(SecretId=secret)["SecretString"]
    key = key.strip()
    if not key or not key.isprintable():
        raise ValueError("Invalid OpenAI API key")
    return key


def request(modelId, messages, inferenceConfig, system=(), toolConfig=None):
    turns = [{"role": "system", "content": b["text"]} for b in system]
    for m in messages:
        calls = []
        texts = []
        for b in m["content"]:
            if "toolResult" in b:
                r = b["toolResult"]
                turns.append({"role": "tool", "tool_call_id": r["toolUseId"], "content": r["content"][0]["text"]})
            elif "toolUse" in b:
                u = b["toolUse"]
                calls.append(
                    {
                        "id": u["toolUseId"],
                        "type": "function",
                        "function": {"name": u["name"], "arguments": json.dumps(u["input"])},
                    }
                )
            else:
                texts.append(b["text"])
        if texts or calls:
            turn = {"role": m["role"], "content": "\n".join(texts) or None}
            if calls:
                turn["tool_calls"] = calls
            turns.append(turn)
    args = {
        "model": modelId,
        "messages": turns,
        "store": False,
        "reasoning_effort": "none",
        "max_completion_tokens": inferenceConfig["maxTokens"],
    }
    if toolConfig:
        args["tools"] = [
            {
                "type": "function",
                "function": {"name": s["name"], "description": s["description"], "parameters": s["inputSchema"]["json"]},
            }
            for s in (t["toolSpec"] for t in toolConfig["tools"])
        ]
        if "toolChoice" in toolConfig:
            args["tool_choice"] = {"type": "function", "function": toolConfig["toolChoice"]["tool"]}
    return args


def assistant(choice, tools):
    msg, finish = choice["message"], choice["finish_reason"]
    if msg.get("refusal") or finish == "content_filter":
        return "refusal", []
    if finish == "length":
        return "max_tokens", []
    text = msg.get("content")
    content = [{"text": text}] if isinstance(text, str) and text else []
    calls = msg.get("tool_calls")
    if finish == "stop" and content and not calls:
        return "end_turn", content
    if finish != "tool_calls" or not calls:
        return "malformed_model_output", []

    ids = set()
    for call in calls:
        fn, ident = call["function"], call["id"]
        try:
            args = json.loads(fn["arguments"])
        except (ValueError, TypeError):
            return "malformed_tool_use", []
        if (
            call["type"] != "function"
            or fn["name"] not in tools
            or not isinstance(args, dict)
            or not isinstance(ident, str)
            or not ident
            or ident in ids
        ):
            return "malformed_tool_use", []
        ids.add(ident)
        content.append({"toolUse": {"toolUseId": ident, "name": fn["name"], "input": args}})
    return "tool_use", content


def response(raw, tools):
    stop, content = assistant(raw["choices"][0], tools)
    usage = raw["usage"]
    details = usage.get("prompt_tokens_details") or {}
    cached = details.get("cached_tokens") or 0
    written = details.get("cache_write_tokens") or 0
    return {
        "output": {"message": {"role": "assistant", "content": content}},
        "stopReason": stop,
        "usage": {
            "inputTokens": usage["prompt_tokens"] - cached - written,
            "cacheWriteInputTokens": written,
            "cacheReadInputTokens": cached,
            "outputTokens": usage["completion_tokens"],
        },
    }


def converse(**kw):
    from opentelemetry import trace

    attrs = {"gen_ai.operation.name": "chat", "gen_ai.provider.name": "openai", "gen_ai.request.model": MODEL}
    with trace.get_tracer(__name__).start_as_current_span(f"chat {MODEL}", attributes=attrs) as span:
        conn = HTTPSConnection("api.openai.com", timeout=300)
        error = "OpenAI request failed"
        try:
            payload = request(**kw)
            conn.request(
                "POST",
                "/v1/chat/completions",
                json.dumps(payload),
                {"Authorization": f"Bearer {api_key()}", "Content-Type": "application/json"},
            )
            res = conn.getresponse()
            if res.status != 200:
                error = f"OpenAI HTTP {res.status}"
                raise RuntimeError(error)
            result = response(json.loads(res.read()), {t["function"]["name"] for t in payload.get("tools", [])})
        except Exception:
            # Provider errors can contain the key, prompt or model output.
            raise RuntimeError(error) from None
        finally:
            conn.close()
        usage = result["usage"]
        span.set_attributes(
            {
                "gen_ai.usage.input_tokens": usage["inputTokens"]
                + usage["cacheReadInputTokens"]
                + usage["cacheWriteInputTokens"],
                "gen_ai.usage.cache_creation.input_tokens": usage["cacheWriteInputTokens"],
                "gen_ai.usage.output_tokens": usage["outputTokens"],
                "gen_ai.usage.cache_read.input_tokens": usage["cacheReadInputTokens"],
            }
        )
        return result
