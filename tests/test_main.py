import main
from quickread import metering


class Answers:
    """A bedrock-runtime stand-in for metering: one Converse answer with usage."""

    def converse(self, **kw):
        return {"usage": {"inputTokens": 1000, "outputTokens": 100}}


def test_routes_the_podcast_agent_and_checks_its_input(monkeypatch):
    seen = []
    monkeypatch.setattr(
        main.agents, "run_podcast_agent", lambda items, topics, llm, session_id: seen.append(session_id) or {"podcast": "p"}
    )
    llm = metering.Metered(Answers())
    assert main.handle({"agent": "podcast", "items": [], "topics": []}, "s1", llm)["podcast"] == "p" and seen == ["s1"]
    assert "needs 'items'" in main.handle({"agent": "podcast", "items": "x", "topics": []}, "s1", llm)["error"]
    assert main.handle({"agent": "nope"}, "s1", llm)["error"] == "unknown agent"


def test_every_answer_reports_what_the_request_used(monkeypatch):
    """specs/017-pr-agent-stacks: a deployed eval run adds up the agent's own tokens from its answers."""

    def digest(cands, topics, llm, session_id, language):
        llm.converse(modelId="eu.amazon.nova-2-lite-v1:0")
        return {"digest": None, "error": "x"}

    monkeypatch.setattr(main.agents, "run_digest_agent", digest)
    out = main.handle({"agent": "digest", "candidates": [], "topics": []}, "s1", metering.Metered(Answers()))
    assert out["error"] == "x" and out["usage"]["tokens"] == {
        "eu.amazon.nova-2-lite-v1:0": {"in": 1000, "out": 100, "cache_read": 0, "cache_write": 0}
    }
    assert out["usage"]["cost_usd"] == round((1000 * 0.429 + 100 * 3.597) / 1e6, 4)
    assert "usage" in main.handle({"agent": "nope"}, "s1", metering.Metered(Answers()))
