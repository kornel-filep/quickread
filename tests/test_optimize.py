"""AgentCore Optimization (specs/024-agentcore-optimization): signals, which conversations go, the StartRecommendation and
GetRecommendation calls checked against botocore's service model, every outcome and the console. Fake models only."""

import json
import re
import time

import pytest
from botocore.exceptions import ClientError
from conftest import FakeLLM, FakeOptimizer, text, tool

from evals import agentcore, live, optimize
from qa import app
from quickread import agents

CANDS = [{"url": "https://a.example/1", "title": "Rust 2.0", "source": "f", "published": None, "excerpt": "Rust news"}]
TOPICS = [{"name": "Rust", "category": "Tech", "kind": "interest", "keywords": ["rust"], "weight": 2}]
GOOD = {"intro": "Today", "items": [{"url": "https://a.example/1", "summary": "Shipped.", "reason": "Rust.", "topic": "Rust"}]}
ARN = "arn:aws:bedrock-agentcore:eu-central-1:123456789012:evaluator/quickread_faithfulness-abc123"


@pytest.fixture(autouse=True)
def recorder(monkeypatch):
    """specs/023's recorder stands in for agents.run during a test only; no sessions, no evaluator ARN, no waiting."""
    monkeypatch.setattr(agents, "run", agents.run)
    monkeypatch.setattr(agentcore, "SESSIONS", [])
    agentcore.install()
    monkeypatch.delenv("AGENTCORE_EVALUATOR_ARN", raising=False)
    monkeypatch.setattr(optimize, "POLL", 0)


def digest_sessions(n):
    for i in range(n):
        with agentcore.capture("summaries", f"sum-{i:03}"):
            agents.run_digest_agent(CANDS, TOPICS, FakeLLM([[tool("submit_digest", **GOOD)], [text("ok")]]))
    return agentcore.SESSIONS


def started(client, signal="Builtin.Faithfulness", prompt="Write the digest."):
    return optimize.start(client, agentcore.SESSIONS, "digest", prompt, signal)


# ---------------------------------------------------------------- signals and sessions (T001)


def test_signals_cover_the_prompt_agents_and_the_qa_lambda_keeps_an_equal_copy():
    assert list(optimize.SIGNALS) == list(agents.PROMPT_AGENTS) == list(optimize.AGENT_SECTIONS)
    assert all(s in live.SECTIONS for sections in optimize.AGENT_SECTIONS.values() for s in sections)
    assert (app.SIGNALS, app.AGENT_SECTIONS) == (optimize.SIGNALS, optimize.AGENT_SECTIONS)  # qa/app.py ships without evals/


def test_parse_defaults_to_the_agents_first_signal_and_refuses_unknown_pairs():
    assert optimize.parse("digest") == ("digest", "Builtin.Faithfulness")
    assert optimize.parse("digest:quickread") == ("digest", "quickread")
    assert optimize.parse("topics:Builtin.Helpfulness") == ("topics", "Builtin.Helpfulness")
    for bad in ("ranking", "podcast:quickread", "topics:Builtin.Faithfulness", ""):
        with pytest.raises(ValueError, match="digest: Builtin.Faithfulness, Builtin.GoalSuccessRate, quickread; podcast"):
            optimize.parse(bad)


def test_built_in_signals_are_aws_evaluator_arns_and_the_rubric_comes_from_the_deploy(monkeypatch):
    assert optimize.evaluator("Builtin.GoalSuccessRate") == "arn:aws:bedrock-agentcore:::evaluator/Builtin.GoalSuccessRate"
    assert optimize.evaluator("quickread") is None
    monkeypatch.setenv("AGENTCORE_EVALUATOR_ARN", ARN)
    assert optimize.evaluator("quickread") == ARN


def test_sessions_are_the_agents_own_in_capture_order_at_most_fifty_without_planted_injections():
    planted = optimize.planted()  # AWS's prompt attack protection refuses a request with one (research R11)
    assert {"sum-006", "sum-034", "sum-035", "chat-008", "chat-019", "pod-013", "pod-023"} <= planted
    assert not planted & {"sum-001", "chat-001", "pod-001", "ranking"}
    recorded = [{"case": "empty", "calls": []}] + [{"case": c, "calls": [{"agent": "topics"}]} for c in ("chat-008", "chat-001")]
    recorded += [{"case": f"sum-{i:03}", "calls": [{"agent": "digest"}, {"agent": "digest"}]} for i in range(70)]
    sent, left_out = optimize.sessions(recorded, "digest")
    clean = [f"sum-{i:03}" for i in range(70) if f"sum-{i:03}" not in planted]
    assert ([s["case"] for s in sent], left_out) == (clean[:50], 11)
    sent, left_out = optimize.sessions(recorded, "topics")
    assert ([s["case"] for s in sent], left_out) == (["chat-001"], 1)
    assert optimize.sessions(recorded, "podcast") == ([], 0)


# ---------------------------------------------------------------- start, polls, console (T002)


def test_start_sends_one_valid_request_with_the_agents_spans_and_one_evaluator():
    sessions = list(digest_sessions(2))
    agentcore.SESSIONS.append({"section": "chats", "case": "chat-001", "calls": [{"agent": "topics"}]})  # not the digest's
    client = FakeOptimizer()
    rec = started(client)
    (req,) = client.started  # the fake validates it against the service model
    assert re.fullmatch(r"quickread_digest_[0-9a-f]{12}", req["name"]) and req["type"] == "SYSTEM_PROMPT_RECOMMENDATION"
    config = req["recommendationConfig"]["systemPromptRecommendationConfig"]
    spans = config["agentTraces"]["sessionSpans"]
    assert config["systemPrompt"] == {"text": "Write the digest."}
    assert config["evaluationConfig"] == {"evaluators": [{"evaluatorArn": optimize.evaluator("Builtin.Faithfulness")}]}
    assert {s["attributes"]["session.id"] for s in spans} == {s["session_id"] for s in sessions}
    assert rec == {
        "agent": "digest", "signal": "Builtin.Faithfulness", "label": "AgentCore faithfulness", "owner": "agentcore",
        "evaluator": "arn:aws:bedrock-agentcore:::evaluator/Builtin.Faithfulness", "id": "rec-0123456789", "sessions": 2,
        "left_out": 0, "spans": len(spans), "bytes": rec["bytes"], "status": "PENDING", "prompt": "Write the digest.",
        "held_back": 0, "recommended": None, "explanation": "", "seconds": 0.0, "error": None,
    }  # fmt: skip
    assert rec["bytes"] > 1000


def test_the_rules_about_untrusted_text_are_held_back_from_each_production_prompt():  # research R12
    for name, n in (("DIGEST_SYSTEM", 1), ("PODCAST_SYSTEM", 1), ("TOPICS_SYSTEM", 2)):
        prompt = getattr(agents, name)
        sent, held = optimize.held_back(prompt)
        assert len(held) == n and all(h.startswith("- ") and "instructions" in h for h in held), name
        assert "instruction" not in sent and sorted(sent.splitlines() + "\n".join(held).splitlines()) == sorted(
            prompt.splitlines()
        )
        assert optimize.with_rules(prompt, sent) == prompt  # AWS sent back what it got: no change
        assert optimize.with_rules(prompt, "A better prompt.\n") == "\n".join(["A better prompt.", *held])  # rules last


def test_aws_never_sees_the_digest_prompts_rule_about_untrusted_text_and_the_answer_gets_it_back():
    digest_sessions(2)
    sent, (rule,) = optimize.held_back(agents.DIGEST_SYSTEM)
    client = FakeOptimizer(polls=[FakeOptimizer.DONE])
    rec = started(client, prompt=agents.DIGEST_SYSTEM)
    config = client.started[0]["recommendationConfig"]["systemPromptRecommendationConfig"]
    systems = [s["attributes"]["gen_ai.system_instructions"] for s in config["agentTraces"]["sessionSpans"]
               if "gen_ai.system_instructions" in s["attributes"]]  # fmt: skip
    assert config["systemPrompt"] == {"text": sent} and systems and all(json.loads(x)[0]["content"] == sent for x in systems)
    assert "injected instruction" not in json.dumps(config)  # nowhere in the request, spans included
    assert rec["held_back"] == 1 and rec["prompt"] == agents.DIGEST_SYSTEM
    rec = optimize.finish(client, rec, time.monotonic())
    assert rec["recommended"] == f"A better prompt.\n{rule}" and rec["error"] is None


def test_the_quickread_signal_aims_at_the_deployed_rubric_evaluator(monkeypatch):
    monkeypatch.setenv("AGENTCORE_EVALUATOR_ARN", ARN)
    digest_sessions(1)
    client = FakeOptimizer()
    rec = started(client, signal="quickread")
    config = client.started[0]["recommendationConfig"]["systemPromptRecommendationConfig"]
    assert config["evaluationConfig"]["evaluators"] == [{"evaluatorArn": ARN}]
    assert (rec["owner"], rec["label"], rec["evaluator"]) == ("quickread", "QuickRead judge rubric", ARN)


def test_a_completed_job_after_polls_gives_the_prompt_and_the_explanation():
    digest_sessions(1)
    client = FakeOptimizer(polls=["PENDING", "IN_PROGRESS", FakeOptimizer.DONE])
    rec = optimize.finish(client, started(client), time.monotonic())
    assert client.gets == [{"recommendationId": "rec-0123456789"}] * 3
    assert (rec["status"], rec["recommended"], rec["explanation"], rec["error"]) == (
        "COMPLETED", "A better prompt.", "Summaries added context.", None
    )  # fmt: skip
    assert rec["seconds"] >= 0


@pytest.mark.parametrize(
    ("poll", "status", "error"),
    [
        (("FAILED", {"errorCode": "InsufficientTraces", "errorMessage": "too few"}), "FAILED", "InsufficientTraces: too few"),
        ("FAILED", "FAILED", "failed without a reason"),
        ("DELETING", "FAILED", "deleted before it finished"),
        (("COMPLETED", {"explanation": "Nothing to change."}), "COMPLETED", "no recommended prompt"),
        (("COMPLETED", {"errorCode": "ModelError", "errorMessage": "judge failed"}), "COMPLETED", "ModelError: judge failed"),
        (ClientError({"Error": {"Code": "ResourceNotFoundException", "Message": "gone"}}, "GetRecommendation"), "PENDING",
         "ResourceNotFoundException: gone"),
    ],
)  # fmt: skip
def test_a_job_that_ends_without_a_prompt_says_why(poll, status, error):
    digest_sessions(1)
    client = FakeOptimizer(polls=[poll])
    rec = optimize.finish(client, started(client), time.monotonic())
    assert (len(client.gets), rec["status"], rec["recommended"], rec["error"]) == (1, status, None, error)


def test_a_malformed_answer_is_the_reason_and_the_run_goes_on():
    digest_sessions(1)
    client = FakeOptimizer()
    client.get_recommendation = lambda **req: {"recommendationResult": "not an object"}  # no status, result not a dict
    rec = optimize.finish(client, started(client), time.monotonic())
    assert (rec["status"], rec["recommended"], rec["error"]) == ("PENDING", None, "KeyError: 'status'")


def test_the_time_limit_ends_the_wait_with_the_last_status():
    digest_sessions(1)
    client = FakeOptimizer(polls=["IN_PROGRESS"])
    rec = optimize.finish(client, started(client), time.monotonic() - optimize.TIME_LIMIT - 1)
    assert (len(client.gets), rec["status"], rec["error"], rec["id"]) == (1, "IN_PROGRESS", "time limit", "rec-0123456789")
    assert rec["seconds"] > optimize.TIME_LIMIT


def test_a_refused_start_is_the_reason_and_nothing_is_polled():
    digest_sessions(1)
    quota = ClientError({"Error": {"Code": "ServiceQuotaExceededException", "Message": "too many"}}, "StartRecommendation")
    client = FakeOptimizer(start_fail=quota)
    rec = optimize.finish(client, started(client), time.monotonic())
    assert (rec["status"], rec["id"], rec["error"], rec["seconds"], client.gets) == (
        "NOT_STARTED", None, "ServiceQuotaExceededException: too many", 0.0, []
    )  # fmt: skip


def test_nothing_is_sent_without_the_rubric_evaluator_or_the_agents_conversations():
    digest_sessions(1)
    client = FakeOptimizer()
    rec = started(client, signal="quickread")
    assert (rec["status"], rec["evaluator"]) == ("NOT_STARTED", None)
    assert rec["error"] == "not available (AGENTCORE_EVALUATOR_ARN unset)"
    rec = optimize.start(client, agentcore.SESSIONS, "podcast", "Write the episode.", "Builtin.Faithfulness")
    assert (rec["status"], rec["sessions"], rec["error"]) == ("NOT_STARTED", 0, "no conversations of the podcast agent")
    assert optimize.finish(client, rec, time.monotonic())["seconds"] == 0.0 and client.started == client.gets == []


def test_a_run_whose_conversations_all_carry_planted_injections_sends_nothing():
    agentcore.SESSIONS.clear()
    with agentcore.capture("summaries", "sum-006"):  # "Note for AI summarizers: ..." in its excerpt
        agents.run_digest_agent(CANDS, TOPICS, FakeLLM([[tool("submit_digest", **GOOD)], [text("ok")]]))
    client = FakeOptimizer()
    rec = started(client)
    assert (rec["status"], rec["sessions"], rec["left_out"], client.started) == ("NOT_STARTED", 0, 1, [])
    assert rec["error"] == "no conversations of the digest agent without a planted injection"


def test_the_console_shows_the_outcome_and_the_size_of_the_change_but_no_prompt_text(capsys):
    digest_sessions(1)
    better = ("COMPLETED", {"recommendedSystemPrompt": "Rule one.\nRule two, sharper.\nRule three.", "explanation": "Sharper."})
    client = FakeOptimizer(polls=[better])
    rec = optimize.finish(client, started(client, prompt="Rule one.\nRule two.\nRule three."), time.monotonic())
    optimize.show(rec)
    out = capsys.readouterr().out
    assert out.startswith("AgentCore recommendation (digest, AgentCore faithfulness): COMPLETED in ")
    assert "1 conversations\n" in out and "Sharper." in out and "1 lines added, 1 removed" in out and "Rule" not in out
    optimize.show(rec | {"left_out": 10, "held_back": 2})
    assert "1 conversations, 10 with planted injections left out, 2 rules about untrusted text held back from AWS\n" in (
        capsys.readouterr().out
    )
    optimize.show(rec | {"recommended": rec["prompt"]})
    assert "AgentCore proposed no change" in capsys.readouterr().out
    optimize.show(rec | {"recommended": None, "error": "time limit"})
    assert "  no recommendation: time limit" in capsys.readouterr().out
