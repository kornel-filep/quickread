"""Claude through the Anthropic API (specs/013-claude-provider): translation, thinking replay, routing, key lookup."""

import copy
import json

import boto3
import pytest
from conftest import FakeLLM, text, tool

from quickread import agents, claude, judge, metering

CANDS = [
    {
        "url": "https://a.example/1",
        "title": "Rust 2.0 ships",
        "source": "f",
        "published": None,
        "excerpt": "Rust 2.0 ships today.",
    }
]
TOPICS = [{"name": "Rust", "category": "Tech", "kind": "interest", "keywords": ["rust"], "weight": 2}]
THINKING = {"type": "thinking", "thinking": "", "signature": "sig-1"}


class Raw:
    def __init__(self, d):
        self.d = d

    def to_dict(self):
        return copy.deepcopy(self.d)


class FakeAnthropic:
    """Answers with Messages API turns; records every request."""

    def __init__(self, turns):
        self.turns, self.requests = list(turns), []
        self.usage = {"input_tokens": 10, "output_tokens": 5}
        self.beta = self
        self.messages = self

    def create(self, **kw):
        self.requests.append(copy.deepcopy(kw))
        content = self.turns.pop(0)
        stop = "tool_use" if any(b["type"] == "tool_use" for b in content) else "end_turn"
        return Raw({"content": content, "stop_reason": stop, "usage": self.usage})


def use(name, _id="tu1", **inp):
    return {"type": "tool_use", "id": _id, "name": name, "input": inp}


@pytest.fixture
def fake(monkeypatch):
    def install(turns, model="claude-haiku-5-5"):
        f = FakeAnthropic(turns)
        monkeypatch.setattr(claude, "_client", f)
        monkeypatch.setattr(agents, "MODEL", model)
        return f

    return install


def test_request_translates_converse_and_drops_what_claude_rejects():
    args = claude.request(
        modelId="claude-sonnet-5-5",
        system=[{"text": "be brief"}],
        messages=[
            {"role": "user", "content": [text("hi")]},
            {"role": "assistant", "content": [tool("read_article", url="u")]},
            {"role": "user", "content": [{"toolResult": {"toolUseId": "t1", "content": [text("nope")], "status": "error"}}]},
        ],
        inferenceConfig={"maxTokens": 8000, "temperature": 0},
        toolConfig={
            "tools": [
                {"toolSpec": {"name": "read_article", "description": "Read.", "inputSchema": {"json": {"type": "object"}}}}
            ],
            "toolChoice": {"tool": {"name": "read_article"}},
        },
    )
    assert args["system"] == "be brief" and args["max_tokens"] == claude.MIN_MAX_TOKENS
    assert args["messages"] == [
        {"role": "user", "content": [{"type": "text", "text": "hi"}]},
        {"role": "assistant", "content": [{"type": "tool_use", "id": "t1", "name": "read_article", "input": {"url": "u"}}]},
        {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t1", "content": "nope", "is_error": True}]},
    ]
    assert args["tools"] == [{"name": "read_article", "description": "Read.", "input_schema": {"type": "object"}}]
    assert "temperature" not in json.dumps(args) and "tool_choice" not in args
    assert args["fallbacks"] == "default"
    assert "fallbacks" not in claude.request(modelId="claude-haiku-5-5", messages=[])  # no server-side fallback there


def test_tool_loop_replays_claude_blocks_unchanged(fake):
    f = fake(
        [[THINKING, {"type": "text", "text": "Reading."}, use("echo", word="x")], [THINKING, {"type": "text", "text": "done"}]]
    )
    tools = {"echo": ("Echo a word.", agents._obj({"word": {"type": "string"}}, ["word"]), lambda word: word * 2)}

    assert agents.run(FakeLLM([]), "sys", [{"role": "user", "content": [text("go")]}], tools) == "done"

    second = f.requests[1]["messages"]
    assert second[1]["content"][0] == THINKING  # thinking block goes back as it came
    assert second[2]["content"] == [{"type": "tool_result", "tool_use_id": "tu1", "content": "xx", "is_error": False}]


def test_digest_agent_on_claude_keeps_the_bedrock_guardrail(fake, guardrail):
    good = {
        "intro": "Today.",
        "items": [{"url": CANDS[0]["url"], "summary": "Rust 2.0 ships today.", "reason": "You follow Rust.", "topic": "Rust"}],
    }
    f = fake([[use("submit_digest", **good)], [{"type": "text", "text": "ok"}]])
    bedrock = FakeLLM([])  # converse would fail: no Bedrock model turns queued

    out = agents.run_digest_agent(CANDS, TOPICS, bedrock)

    assert out["digest"]["items"][0]["url"] == CANDS[0]["url"]
    assert bedrock.guard_calls and not bedrock.requests  # screening and grounding on Bedrock, writing on Claude
    assert len(f.requests) == 2


def test_nova_ids_never_touch_the_anthropic_api(monkeypatch):
    monkeypatch.setattr(claude, "client", lambda: pytest.fail("Anthropic API called for a Bedrock model"))
    llm = FakeLLM([[text("hi")]])
    assert agents.converse(llm, modelId="eu.anthropic.claude-x", messages=[])["stopReason"] == "end_turn"


def test_judge_on_claude_reads_the_tool_answer(fake, monkeypatch):
    verdict = {"i": 0, "supported": True, "facts_kept": 1, "why": "ok"}
    f = fake([[use("record_verdicts", verdicts=[verdict])]])
    monkeypatch.setattr(judge, "JUDGE_MODEL", "claude-sonnet-5-5")

    got = judge.verdicts(FakeLLM([]), [{"title": "t", "excerpt": "e", "key_facts": ["f"]}], ["s"])

    assert got == {0: verdict} and f.requests[0]["model"] == "claude-sonnet-5-5"


def test_api_key_from_env_else_secret(aws, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-env")
    assert claude.api_key() == "sk-env"
    monkeypatch.delenv("ANTHROPIC_API_KEY")
    boto3.client("secretsmanager").create_secret(Name="quickread/anthropic", SecretString="sk-secret\n")
    assert claude.api_key() == "sk-secret"


def test_a_prose_answer_from_the_judge_gives_no_verdicts(fake, monkeypatch):
    fake([[{"type": "text", "text": "All supported."}]])
    monkeypatch.setattr(judge, "JUDGE_MODEL", "claude-sonnet-5-5")
    assert judge.verdicts(FakeLLM([]), [{"title": "t", "excerpt": "e", "key_facts": []}], ["s"]) == {}


def test_metered_client_counts_claude_tokens(fake):  # specs/019-prompt-experiments: a run's cost includes Claude
    fake([[{"type": "text", "text": "hi"}]])
    llm = metering.Metered(FakeLLM([]))
    agents.converse(llm, modelId="claude-haiku-5-5", messages=[{"role": "user", "content": [text("hi")]}])
    assert llm.tokens == {"claude-haiku-5-5": [10, 5, 0, 0]}


def test_cache_points_become_cache_control_on_the_block_before():  # specs/022-prompt-caching
    cp, mark = agents.CACHE_POINT, {"type": "ephemeral"}
    args = claude.request(
        modelId="claude-haiku-5-5",
        system=[{"text": "be brief"}, cp],
        messages=[
            {"role": "user", "content": [text("hi"), cp]},
            {"role": "assistant", "content": [tool("read_article", url="u")]},
            {"role": "user", "content": [{"toolResult": {"toolUseId": "t1", "content": [text("page")]}}, cp]},
        ],
    )
    assert args["system"] == [{"type": "text", "text": "be brief", "cache_control": mark}]
    assert args["messages"][0]["content"] == [{"type": "text", "text": "hi", "cache_control": mark}]
    assert args["messages"][2]["content"] == [
        {"type": "tool_result", "tool_use_id": "t1", "content": "page", "is_error": False, "cache_control": mark}
    ]
    assert "cachePoint" not in json.dumps(args)


def test_cached_claude_run_marks_its_requests_and_counts_the_cache(fake, monkeypatch):
    monkeypatch.setattr(agents, "CACHE", True)
    f = fake([[THINKING, use("echo", word="x")], [THINKING, {"type": "text", "text": "done"}]])
    f.usage = {"input_tokens": 10, "output_tokens": 5, "cache_read_input_tokens": 700, "cache_creation_input_tokens": 60}
    tools = {"echo": ("Echo a word.", agents._obj({"word": {"type": "string"}}, ["word"]), lambda word: word * 2)}
    llm = metering.Metered(FakeLLM([]))

    assert agents.run(llm, "sys", [{"role": "user", "content": [text("go")]}], tools) == "done"

    mark = {"type": "ephemeral"}
    second = f.requests[1]
    assert second["system"] == [{"type": "text", "text": "sys", "cache_control": mark}]
    assert second["messages"][0]["content"][-1]["cache_control"] == mark  # where the first call wrote the cache
    assert second["messages"][2]["content"][-1]["cache_control"] == mark  # the tool result, written for the next call
    assert second["messages"][1]["content"][0] == THINKING and "cache_control" not in json.dumps(second["messages"][1])
    assert llm.tokens == {"claude-haiku-5-5": [20, 10, 1400, 120]}
