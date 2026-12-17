"""AgentCore Runtime entrypoint (contracts/agent-runtime.md)."""

import logging

from bedrock_agentcore import BedrockAgentCoreApp

from quickread import agents, learning, metering, stories

app = BedrockAgentCoreApp()
log = logging.getLogger("quickread")


def handle(payload, session_id, llm=None):
    """One request -> the agent's answer plus `usage` (tokens and guardrail units it spent; specs/017-pr-agent-stacks)."""
    if not isinstance(payload, dict):
        return {"error": "payload must be a JSON object"}
    llm = llm or metering.Metered(agents.client())
    return {**route(payload, session_id, llm), "usage": llm.usage()}


def route(payload, session_id, llm):
    try:
        if payload.get("agent") == "classify":
            model = payload.get("model")
            if not isinstance(model, str) or not metering.price(model)[0]:
                return {"error": "Unknown learning model"}
            return {"labels": learning.classify(payload["texts"], model, llm, session_id)}
        if payload.get("agent") == "digest":
            if "comparisons" in payload:
                return stories.compare(payload["comparisons"], llm, session_id)
            if not isinstance(payload.get("candidates"), list) or not isinstance(payload.get("topics"), list):
                return {"error": "digest needs 'candidates' and 'topics' lists"}
            language = payload.get("language", "en")
            if language not in ("hu", "en"):
                return {"error": "Unsupported language"}
            return agents.run_digest_agent(
                payload["candidates"], payload["topics"], llm, session_id=session_id, language=language
            )
        if payload.get("agent") == "podcast":
            if not isinstance(payload.get("items"), list) or not isinstance(payload.get("topics"), list):
                return {"error": "podcast needs 'items' and 'topics' lists"}
            return agents.run_podcast_agent(payload["items"], payload["topics"], llm, session_id=session_id)
        if payload.get("agent") == "topics":
            return agents.chat(payload, session_id, llm)
        return {"error": "unknown agent"}
    except Exception as e:  # noqa: BLE001 - callers get a short reason, details go to the log
        log.error("agent failed (%s)", type(e).__name__)
        return {"error": type(e).__name__}


@app.entrypoint
def invoke(payload, context):
    return handle(payload, context.session_id)


if __name__ == "__main__":
    app.run()
