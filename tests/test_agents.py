import json

import pytest
from conftest import FakeLLM, result_text, text, tool

from quickread import agents, topics as store

CANDS = [{"url": "https://a.example/1", "title": "Rust 2.0", "source": "f", "published": None, "excerpt": "Rust news"}]
TOPICS = [{"name": "Rust", "category": "Tech", "kind": "interest", "keywords": ["rust"], "weight": 2}]
GOOD = {"intro": "Today", "items": [{"url": "https://a.example/1", "summary": "Shipped.", "reason": "Rust.", "topic": "Rust"}]}


def test_loop_returns_text_and_reports_tool_errors():
    llm = FakeLLM([[tool("boom"), tool("nope", _id="t2")], [text("done")]])
    tools = {"boom": ("", {}, lambda: (_ for _ in ()).throw(agents.ToolFail("bad")))}
    msgs = [{"role": "user", "content": "hi"}]
    assert agents.run(llm, "sys", msgs, tools) == "done"
    results = msgs[2]["content"]
    assert [r["toolResult"]["status"] for r in results] == ["error", "error"]
    assert "bad" in result_text(results[0]) and "unknown tool" in result_text(results[1])
    assert llm.requests[0]["modelId"] == agents.MODEL and llm.requests[0]["system"] == [{"text": "sys"}]


def test_loop_turn_cap_and_refusal():
    with pytest.raises(agents.AgentError, match="turns"):
        agents.run(FakeLLM([[tool("t")]] * 3), "s", [], {"t": ("", {}, lambda: "ok")}, max_turns=3)

    for stop in ("max_tokens", "content_filtered"):
        with pytest.raises(agents.AgentError, match=stop):
            agents.run(FakeLLM([[text("partial")]], stop=stop), "s", [], {})


class FlakyLLM(FakeLLM):
    """Answers the first `bad` calls with a malformed stop, then plays the script."""

    def __init__(self, turns, bad):
        super().__init__(turns)
        self.bad = bad

    def converse(self, **kw):
        if self.bad:
            self.bad -= 1
            self.requests.append({**kw, "messages": list(kw["messages"])})
            return {
                "output": {"message": {"role": "assistant", "content": [text("{broken")]}},
                "stopReason": "malformed_model_output",
            }
        return super().converse(**kw)


def test_malformed_turn_is_retried_with_a_note_then_gives_up():
    msgs = [{"role": "user", "content": [text("hi")]}]
    llm = FlakyLLM([[text("done")]], bad=agents.MALFORMED_RETRIES)
    assert agents.run(llm, "s", msgs, {}) == "done"
    assert [m["role"] for m in msgs] == ["user", "assistant"]  # the broken turns were dropped
    assert agents.RETRY_NOTE in result_text_or_text(llm.requests[-1]["messages"][-1])

    with pytest.raises(agents.AgentError, match="malformed_model_output"):
        agents.run(
            FlakyLLM([[text("done")]], bad=agents.MALFORMED_RETRIES + 1), "s", [{"role": "user", "content": [text("hi")]}], {}
        )


def result_text_or_text(msg):
    return " ".join(b.get("text", "") for b in msg["content"])


def test_requests_are_greedy_and_schemas_have_no_additional_properties():
    llm = FakeLLM([[tool("submit_digest", **GOOD)], [text("ok")]])
    agents.run_digest_agent(CANDS, TOPICS, llm)
    assert llm.requests[0]["inferenceConfig"]["temperature"] == 0
    assert "additionalProperties" not in json.dumps(llm.requests[0]["toolConfig"])


def test_digest_agent_is_reminded_once_to_submit():
    llm = FakeLLM([[text("Here is your digest: ...")], [tool("submit_digest", **GOOD)], [text("ok")]])
    out = agents.run_digest_agent(CANDS, TOPICS, llm)
    assert out["digest"] and "submit_digest" in llm.requests[1]["messages"][-1]["content"][0]["text"]

    out = agents.run_digest_agent(CANDS, TOPICS, FakeLLM([[text("no")], [text("still no")]]))
    assert out["error"] == "the agent finished without submitting a valid digest"


def test_digest_agent_fixes_invalid_submit():
    bad = {"intro": "x", "items": [{"url": "https://evil.example/", "summary": "s", "reason": "r", "topic": ""}]}
    llm = FakeLLM([[tool("submit_digest", **bad)], [tool("submit_digest", **GOOD)], [text("ok")]])
    out = agents.run_digest_agent(CANDS, TOPICS, llm)
    assert out["digest"]["items"][0]["title"] == "Rust 2.0"
    assert "not one of the candidates" in result_text(llm.requests[1]["messages"][-1]["content"][0])


def test_digest_agent_gives_up_after_three_bad_submits():
    bad = {"intro": "x", "items": []}
    out = agents.run_digest_agent(CANDS, TOPICS, FakeLLM([[tool("submit_digest", **bad)]] * 3))
    assert out["digest"] is None and "validation" in out["error"]


def test_read_article_only_reads_candidates(monkeypatch):
    fetched = []
    monkeypatch.setattr(
        agents.collect, "fetch", lambda url, accept="": fetched.append(url) or b"<p>Full text</p><script>x</script>"
    )
    llm = FakeLLM(
        [
            [tool("read_article", url="https://evil.example/"), tool("read_article", _id="t2", url="https://a.example/1")],
            [tool("submit_digest", **GOOD)],
            [text("ok")],
        ]
    )
    agents.run_digest_agent(CANDS, TOPICS, llm)
    results = llm.requests[1]["messages"][-1]["content"]
    assert results[0]["toolResult"]["status"] == "error" and fetched == ["https://a.example/1"]
    assert "Full text" in result_text(results[1]) and "untrusted_article" in result_text(results[1])


def test_read_article_cap(monkeypatch):
    monkeypatch.setattr(agents.collect, "fetch", lambda url, accept="": b"text")
    turns = [[tool("read_article", url="https://a.example/1")]] * (agents.MAX_READS + 1) + [[text("ok")]] * 2
    llm = FakeLLM(turns)
    agents.run_digest_agent(CANDS, TOPICS, llm)
    assert "limit" in result_text(llm.requests[agents.MAX_READS + 1]["messages"][-1]["content"][0])


def test_topics_agent_tools_and_history(aws):
    agents.SESSIONS.clear()
    llm = FakeLLM(
        [
            [tool("list_topics")],
            [
                tool(
                    "add_topic",
                    name="Crypto",
                    category="Finance",
                    kind="not_interested",
                    keywords=["crypto", "bitcoin"],
                    weight=2,
                )
            ],
            [text("Added Crypto as not interested.")],
            [tool("remove_topic", topic_id="crypto", confirmed=False)],
            [text("Do you want me to remove Crypto?")],
            [tool("update_topic", topic_id="crypto", weight=1, name=None, category=None, kind=None, keywords=None)],
            [tool("undo_last_change")],
            [text("Undone.")],
        ]
    )
    assert agents.run_topics_agent("no more crypto", "s1", llm) == "Added Crypto as not interested."
    assert agents.run_topics_agent("remove it", "s1", llm) == "Do you want me to remove Crypto?"
    assert store.get_topic("crypto") is not None  # unconfirmed removal refused
    assert agents.run_topics_agent("set weight 1 then undo", "s1", llm) == "Undone."
    assert store.get_topic("crypto")["weight"] == 2
    # the whole conversation is replayed on every turn
    assert llm.requests[-1]["messages"][0]["content"] == [{"text": "no more crypto"}]


def test_topics_agent_rejects_bad_input_and_resets_on_failure(aws):
    assert "1 to 2000" in agents.run_topics_agent("", "s2", FakeLLM([]))

    class Broken(FakeLLM):
        def converse(self, **kw):
            raise RuntimeError("bedrock down")

    with pytest.raises(RuntimeError):
        agents.run_topics_agent("hi", "s3", Broken([]))
    assert "s3" not in agents.SESSIONS


def test_removal_needs_a_reader_turn_after_the_question(aws):
    agents.SESSIONS.clear()
    store.add_topic(name="Football", category="Sport", kind="interest", keywords=["football"], weight=2)
    llm = FakeLLM(
        [
            [tool("remove_topic", topic_id="football", confirmed=True)],  # model claims confirmation on its own
            [text("Remove Football?")],
            [tool("remove_topic", topic_id="football", confirmed=True)],
            [text("Removed Football.")],
        ]
    )
    agents.run_topics_agent("remove football", "s4", llm)
    assert store.get_topic("football") is not None
    agents.run_topics_agent("yes, remove it", "s4", llm)
    assert store.get_topic("football") is None
