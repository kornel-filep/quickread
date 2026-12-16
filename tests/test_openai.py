import json
from unittest.mock import Mock

import pytest

from quickread import agents, judge, metering

MODEL = "gpt-6-luna"


@pytest.fixture
def api(monkeypatch):
    from quickread import openai

    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    conn = Mock()
    monkeypatch.setattr(openai, "HTTPSConnection", lambda host, timeout: conn)
    conn.getresponse.return_value.status = 200
    openai.api_key.cache_clear()
    yield conn
    openai.api_key.cache_clear()


def reply(text=None, calls=(), finish=None):
    msg = {
        "content": text,
        "tool_calls": [
            {"id": str(i), "type": "function", "function": {"name": name, "arguments": args}}
            for i, (name, args) in enumerate(calls)
        ],
    }
    return json.dumps(
        {
            "choices": [{"message": msg, "finish_reason": finish or ("tool_calls" if calls else "stop")}],
            "usage": {
                "prompt_tokens": 2000,
                "prompt_tokens_details": {"cached_tokens": 1000, "cache_write_tokens": 400},
                "completion_tokens": 100,
            },
        }
    )


def test_independent_agent_and_parallel_results(api):
    default = agents.MODEL
    api.getresponse.return_value.read.side_effect = [reply(calls=[("echo", '{"x":"a"}'), ("echo", '{"x":"b"}')]), reply("ok")]
    llm = metering.Metered(None)
    messages = [{"role": "user", "content": [{"text": "question"}]}]
    assert agents.run(llm, "system", messages, {"echo": ("echo", {"type": "object"}, lambda x: x)}, model=MODEL) == "ok"
    assert agents.MODEL == default
    sent = json.loads(api.request.call_args.args[2])
    assert sent["reasoning_effort"] == "none"
    assert sent["model"] == MODEL and sent["store"] is False and "cachePoint" not in str(sent)
    assert sent["messages"][-2:] == [{"role": "tool", "tool_call_id": str(i), "content": x} for i, x in enumerate("ab")]
    assert llm.tokens == {MODEL: [1200, 200, 2000, 800]}
    assert llm.cost() == pytest.approx(0.00034)


def test_judge_uses_managed_key_and_forced_tool(api, monkeypatch):
    from quickread import openai

    monkeypatch.delenv("OPENAI_API_KEY")
    secrets = Mock()
    secrets.get_secret_value.return_value = {"SecretString": "managed-key\n"}
    monkeypatch.setattr(openai.boto3, "client", lambda service: secrets)
    monkeypatch.setattr(judge, "JUDGE_MODEL", MODEL)
    api.getresponse.return_value.read.return_value = reply(calls=[("record_verdicts", '{"verdicts":[{"i":0,"supported":true}]}')])
    assert judge.verdicts(None, [{"title": "a", "excerpt": "b", "key_facts": []}], ["b"])[0]["supported"]
    secrets.get_secret_value.assert_called_once_with(SecretId="quickread/openai")
    assert api.request.call_args.args[3]["Authorization"] == "Bearer managed-key"
    assert json.loads(api.request.call_args.args[2])["tool_choice"] == {
        "type": "function",
        "function": {"name": "record_verdicts"},
    }


@pytest.mark.parametrize("finish,args", [("length", "{}"), ("content_filter", "{}"), ("tool_calls", "["), ("tool_calls", "[]")])
def test_bad_turn_runs_no_tools(api, finish, args):
    action = Mock()
    api.getresponse.return_value.read.return_value = reply(calls=[("act", "{}"), ("act", args)], finish=finish)
    with pytest.raises(agents.AgentError):
        agents.run(None, "s", [{"role": "user", "content": [{"text": "q"}]}], {"act": ("action", {}, action)}, model=MODEL)
    action.assert_not_called()


def test_no_fallback_or_error_body(api):
    api.getresponse.return_value.status = 429
    llm = Mock()
    with pytest.raises(RuntimeError, match="^OpenAI HTTP 429$"):
        agents.run(llm, "s", [], {}, model=MODEL)
    api.getresponse.return_value.read.assert_not_called()
    llm.converse.assert_not_called()


def test_unknown_tool_and_duplicate_ids_reject_the_entire_turn(api):
    action = Mock()
    duplicate = json.loads(reply(calls=[("act", "{}"), ("act", "{}")]))
    duplicate["choices"][0]["message"]["tool_calls"][1]["id"] = "0"
    api.getresponse.return_value.read.side_effect = [
        reply(calls=[("act", "{}"), ("unexpected", "{}")]),
        json.dumps(duplicate),
        reply("done"),
    ]
    assert (
        agents.run(None, "s", [{"role": "user", "content": [{"text": "q"}]}], {"act": ("action", {}, action)}, model=MODEL)
        == "done"
    )
    action.assert_not_called()


def test_story_comparison_uses_selected_model_for_one_batch(api):
    from quickread import stories

    default = agents.MODEL
    pair = {"id": 0, "before": ["Atlas enters preview."], "now": "Atlas is generally available."}
    answer = {"id": 0, "kind": "development", "prior": 0, "before": pair["before"][0], "now": pair["now"]}
    selected = {"id": 0, "kind": "development", "before": "B1", "now": "N1"}
    api.getresponse.return_value.read.return_value = reply(calls=[("record_comparisons", json.dumps({"results": [selected]}))])
    llm = metering.Metered(None)
    assert stories.compare([pair], llm, "story-session", model=MODEL)["results"] == [answer]
    assert agents.MODEL == default
    assert json.loads(api.request.call_args.args[2])["model"] == MODEL
    assert llm.tokens == {MODEL: [600, 100, 1000, 400]}
