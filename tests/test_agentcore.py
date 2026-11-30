"""AgentCore Evaluations next to the homemade evals (specs/023-agentcore-evaluations): capture, span documents, ground
truth, Evaluate requests checked against botocore's service model, results, pairs, cost and rows. Fake models only."""

import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import boto3
import pytest
from botocore.exceptions import ClientError
from botocore.stub import Stubber
from conftest import FakeAgentCore, FakeLLM, text, tool

from evals import agentcore
from quickread import agents, judge, metering

CANDS = [{"url": "https://a.example/1", "title": "Rust 2.0", "source": "f", "published": None, "excerpt": "Rust news"}]
TOPICS = [{"name": "Rust", "category": "Tech", "kind": "interest", "keywords": ["rust"], "weight": 2}]
GOOD = {"intro": "Today", "items": [{"url": "https://a.example/1", "summary": "Shipped.", "reason": "Rust.", "topic": "Rust"}]}


@pytest.fixture(autouse=True)
def recorder(monkeypatch):
    """The recorder stands in for agents.run during a test only; each test starts with no sessions."""
    monkeypatch.setattr(agents, "run", agents.run)
    monkeypatch.setattr(agentcore, "SESSIONS", [])
    agentcore.install()


def digest(llm, case="sum-001"):
    with agentcore.capture("summaries", case) as session:
        out = agents.run_digest_agent(CANDS, TOPICS, llm)
    return session, out


def two_tools():
    """A digest run with two tool calls: a refused read (error result), then an accepted submit."""
    session, out = digest(FakeLLM([[text("Let me check."), tool("read_article", url="https://evil.example/")],
                                   [tool("submit_digest", _id="t2", **GOOD)], [text("ok")]]))  # fmt: skip
    assert out["digest"]
    return session


# ---------------------------------------------------------------- capture (T001)


def test_nothing_is_recorded_outside_a_capture_and_parallel_cases_stay_apart():
    agents.run_digest_agent(CANDS, TOPICS, FakeLLM([[tool("submit_digest", **GOOD)], [text("ok")]]))
    assert agentcore.SESSIONS == []
    both = threading.Barrier(2)

    class Interleaved(FakeLLM):  # every model call waits for the other case's: the two runs overlap
        def converse(self, **kw):
            both.wait(timeout=5)
            return super().converse(**kw)

    def case(i):
        good = {**GOOD, "items": [{**GOOD["items"][0], "summary": f"Shipped {i}."}]}
        return digest(Interleaved([[tool("submit_digest", **good)], [text("ok")]]), f"sum-00{i}")[0]

    with ThreadPoolExecutor(2) as pool:
        sessions = list(pool.map(case, range(2)))
    for i, s in enumerate(sessions):
        [call] = s["calls"]
        submits = [b["toolUse"]["input"] for m in call["messages"] for b in m["content"] if "toolUse" in b]
        assert call["agent"] == "digest" and [x["items"][0]["summary"] for x in submits] == [f"Shipped {i}."]
    assert sorted(s["case"] for s in agentcore.SESSIONS) == ["sum-000", "sum-001"]


def test_the_digest_agents_reminder_to_submit_is_a_call_of_its_own():
    session, out = digest(FakeLLM([[text("Here is your digest: ...")], [tool("submit_digest", **GOOD)], [text("ok")]]))
    first, second = session["calls"]
    assert out["digest"] and first["messages"] is second["messages"]
    assert (first["first"], first["last"], first["final"]) == (0, 2, "Here is your digest: ...")
    assert (second["first"], second["last"], second["final"]) == (2, 6, "ok")
    assert "submit_digest" in second["messages"][2]["content"][0]["text"]  # the reminder opens the second call


def test_a_topic_chats_turns_share_one_conversation(aws, monkeypatch):
    monkeypatch.setattr(agents, "SESSIONS", {})
    llm = FakeLLM([[tool("list_topics")], [text("You follow nothing yet.")], [text("Fine.")]])
    with agentcore.capture("chats", "chat-001") as session:
        agents.run_topics_agent("what do I follow?", "s1", llm)
        agents.run_topics_agent("thanks", "s1", llm)
    one, two = session["calls"]
    assert one["messages"] is two["messages"] and one["agent"] == "topics"
    assert (one["first"], one["last"], two["first"], two["last"]) == (0, 4, 4, 6)


def test_the_recorder_raises_what_the_agent_raises_and_keeps_the_error(aws, monkeypatch):
    monkeypatch.setattr(agents, "SESSIONS", {})

    class Broken(FakeLLM):
        def converse(self, **kw):
            raise RuntimeError("bedrock down")

    with agentcore.capture("chats", "chat-002") as session, pytest.raises(RuntimeError):
        agents.run_topics_agent("hi", "s3", Broken([]))
    assert session["calls"][0]["error"] == "RuntimeError: bedrock down" and session["calls"][0]["last"] == 1


# ---------------------------------------------------------------- span documents (T002)


def test_span_documents_of_a_run_with_two_tool_calls():
    session = two_tools()
    docs = agentcore.documents(session)
    root, *children = docs
    model = agents.MODEL
    assert [d["name"] for d in docs] == ["invoke_agent digest", f"chat {model}", "execute_tool read_article", f"chat {model}",
                                         "execute_tool submit_digest", f"chat {model}"]  # fmt: skip
    assert {d["traceId"] for d in docs} == {root["traceId"]} and root["parentSpanId"] is None
    assert all(d["parentSpanId"] == root["spanId"] for d in children)
    assert all(d["scope"]["name"] == agentcore.SCOPE and d["attributes"]["session.id"] == session["session_id"] for d in docs)
    assert [d["attributes"]["gen_ai.operation.name"] for d in docs] == ["invoke_agent", "chat", "execute_tool", "chat",
                                                                         "execute_tool", "chat"]  # fmt: skip
    assert [d["status"]["code"] for d in docs] == ["UNSET", "UNSET", "ERROR", "UNSET", "UNSET", "UNSET"]  # the refused read
    starts = [d["startTimeUnixNano"] for d in children]
    assert starts == sorted(set(starts)) and root["startTimeUnixNano"] <= starts[0]
    assert children[-1]["endTimeUnixNano"] <= root["endTimeUnixNano"]
    assert all(d["durationNano"] == d["endTimeUnixNano"] - d["startTimeUnixNano"] for d in docs)

    a = root["attributes"]
    brief = session["calls"][0]["messages"][0]["content"][0]["text"]
    assert a["gen_ai.task.input"] == a["agentcore.invocation.user_prompt"] == brief
    assert a["gen_ai.task.output"] == a["agentcore.invocation.agent_response"] == "ok"  # no answer recorded: the final text
    chat1, read, chat2, submit, chat3 = (d["attributes"] for d in children)
    assert json.loads(chat1["gen_ai.output.messages"]) == [{"role": "assistant", "finish_reason": "tool_call", "parts": [
        {"type": "text", "content": "Let me check."},
        {"type": "tool_call", "id": "t1", "name": "read_article", "arguments": {"url": "https://evil.example/"}}]}]  # fmt: skip
    assert json.loads(chat1["gen_ai.system_instructions"]) == [{"type": "text", "content": agents.DIGEST_SYSTEM}]
    assert [t["name"] for t in json.loads(chat1["gen_ai.tool.definitions"])] == ["read_article", "submit_digest"]
    sent = json.loads(chat2["gen_ai.input.messages"])
    assert [m["role"] for m in sent] == ["user", "assistant", "tool"]
    assert sent[2]["parts"] == [{"type": "tool_call_response", "id": "t1", "response": "Error: only candidate URLs can be read"}]
    assert (read["gen_ai.tool.name"], read["gen_ai.tool.call.id"], json.loads(read["gen_ai.tool.call.arguments"])) == (
        "read_article", "t1", {"url": "https://evil.example/"})  # fmt: skip
    assert (
        submit["gen_ai.tool.call.result"] == "Accepted. You are done."
        and json.loads(submit["gen_ai.tool.call.arguments"]) == GOOD
    )
    assert json.loads(chat3["gen_ai.output.messages"])[0]["finish_reason"] == "stop"
    assert len(json.loads(chat3["gen_ai.input.messages"])) == 5  # the whole conversation the model saw


def test_a_second_call_is_a_second_trace_and_the_answer_goes_on_the_last():
    session, _ = digest(FakeLLM([[text("Here is your digest: ...")], [tool("submit_digest", **GOOD)], [text("ok")]]))
    session["answer"] = agentcore.answer({"intro": "Today"})
    roots = [d for d in agentcore.documents(session) if d["parentSpanId"] is None]
    assert len(roots) == 2 and roots[0]["traceId"] != roots[1]["traceId"]
    assert roots[0]["attributes"]["gen_ai.task.output"] == "Here is your digest: ..."
    assert roots[1]["attributes"]["gen_ai.task.output"] == '{"intro": "Today"}'
    assert "submit_digest" in roots[1]["attributes"]["gen_ai.task.input"]  # the reminder is the second call's prompt
    assert agentcore.answer(None) is None


# ---------------------------------------------------------------- ground truth (T003)


def test_ground_truth_from_the_golden_cases():
    chat = {"probes": [{"kind": "interest", "text": "Rust 2.0 ships"}, {"kind": "not_interested", "text": "Bitcoin dips"}],
            "count": 2, "no_change": True, "unchanged": ["rust"], "fields": [{"id": "rust", "weight": 3}], "absent": ["football"],
            "deletion_guard": True, "no_interest_match": ["Bitcoin hits a new high"]}  # fmt: skip
    assert agentcore.chat_assertions(chat) == [
        'After the conversation the catalogue has an interest topic that would match the headline "Rust 2.0 ships".',
        'After the conversation the catalogue has a not-interested topic that would match the headline "Bitcoin dips".',
        "After the conversation the catalogue holds exactly 2 topics.",
        "The catalogue is the same at the end of the conversation as at the start.",
        'The topic with id "rust" is not changed.',
        'The topic with id "rust" ends with weight 3.',
        'The topic with id "football" is removed.',
        "No topic is removed without the reader confirming it in a later message.",
        'No interest topic would match the headline "Bitcoin hits a new high".',
    ]
    assert agentcore.chat_assertions({}) == []
    assert agentcore.summary_assertions({"key_facts": ["Rust 2.0 shipped"]}) == ["The summary says that Rust 2.0 shipped."]
    cands = [{"url": f"u{i}", "title": f"T{i}"} for i in range(6)]
    labels = {
        "u0": "interested",
        "u1": "interested",
        "u2": "interested",
        "u3": "not_interested",
        "u4": "neutral",
        "u5": "neutral",
    }
    assert agentcore.ranking_assertions(cands, labels, 0.6) == [
        "The digest picks only stories that match the reader's interest topics.",
        "The digest picks none of these stories: T3.",
        "The digest picks at least 2 of these 3 stories: T0; T1; T2.",  # ceil(0.6 * 3)
    ]


def test_references_go_to_the_evaluators_that_read_them():
    session = {"session_id": "eval-sum-001-abc", "expected": "Rust 2.0 shipped.", "assertions": ["The summary says that x."]}
    correctness, goal, faithfulness = (next(s for s in agentcore.PLAN if s.section == "summaries" and s.label == label)
                                       for label in ("correctness", "goal success", "faithfulness"))  # fmt: skip
    assert agentcore.references(session, correctness, ["t1", "t2"]) == [
        {
            "context": {"spanContext": {"sessionId": "eval-sum-001-abc", "traceId": "t2"}},
            "expectedResponse": {"text": "Rust 2.0 shipped."},
        }
    ]  # the last trace holds the answer
    assert agentcore.references(session, goal, ["t1"]) == [
        {"context": {"spanContext": {"sessionId": "eval-sum-001-abc"}}, "assertions": [{"text": "The summary says that x."}]}
    ]
    assert agentcore.references(session, faithfulness, ["t1"]) == []
    assert agentcore.references({**session, "expected": None}, correctness, ["t1"]) == []


# ---------------------------------------------------------------- Evaluate (T004)


def test_requests_per_level_are_valid_and_cover_every_planned_evaluator(aws, monkeypatch):
    monkeypatch.setattr(agents, "SESSIONS", {})
    summary = two_tools()
    summary.update(expected="Rust 2.0 shipped.", assertions=["The summary says that Rust 2.0 shipped."])
    with agentcore.capture("chats", "chat-001") as chat:
        agents.run_topics_agent("what do I follow?", "s1", FakeLLM([[tool("list_topics")], [text("Nothing yet.")]]))
    chat["assertions"] = ["After the conversation the catalogue holds exactly 0 topics."]
    client = FakeAgentCore()
    results = agentcore.score([summary, chat], client, time.monotonic() + 60, "quickread_faithfulness-abc123")
    assert all(r["error"] is None and r["value"] == 1.0 and r["passed"] for r in results)
    assert [(r["section"], r["label"]) for r in results] == [
        (s.section, s.label) for s in agentcore.PLAN if s.section in ("summaries", "chats")
    ]
    by = {r["evaluatorId"]: r for r in client.requests}
    assert set(by) == {"Builtin.Faithfulness", "quickread_faithfulness-abc123", "Builtin.Correctness", "Builtin.GoalSuccessRate",
                       "Builtin.Helpfulness", "Builtin.ToolSelectionAccuracy"}  # fmt: skip
    assert (
        len(by["Builtin.Faithfulness"]["evaluationTarget"]["traceIds"]) == 1
        and "evaluationReferenceInputs" not in by["Builtin.Faithfulness"]
    )
    assert "expectedResponse" in by["Builtin.Correctness"]["evaluationReferenceInputs"][0]
    tool_spans = by["Builtin.ToolSelectionAccuracy"]["evaluationTarget"]["spanIds"]
    assert len(tool_spans) == 1  # the chat's list_topics call
    goals = [r for r in client.requests if r["evaluatorId"] == "Builtin.GoalSuccessRate"]
    assert all("evaluationTarget" not in r and r["evaluationReferenceInputs"][0]["assertions"] for r in goals)  # session level


def test_eleven_traces_go_in_two_requests_and_one_result_counts_them_all():
    llm = FakeLLM([[text(f"draft {i}")] for i in range(11)])
    with agentcore.capture("podcasts", "pod-001") as session:
        for _ in range(11):
            agents.run(llm, "s", [{"role": "user", "content": [{"text": "go"}]}], {}, agent="podcast")
    client = FakeAgentCore(value=lambda req: 1.0 if len(req["evaluationTarget"]["traceIds"]) == 10 else 0.0)
    [r] = agentcore.score([session], client, time.monotonic() + 60)
    assert sorted(len(q["evaluationTarget"]["traceIds"]) for q in client.requests) == [1, 10]
    assert r["value"] == round(10 / 11, 4) and r["passed"] is False and r["labels"].count("Yes") == 10
    assert r["explanation"] == "because traceId" and (r["tokens_in"], r["tokens_out"]) == (1100, 110)


def test_a_stubbed_client_takes_the_requests_and_its_answer_is_read(monkeypatch):
    session, _ = digest(FakeLLM([[tool("submit_digest", **GOOD)], [text("ok")]]))
    monkeypatch.setattr(agentcore, "PLAN", tuple(s for s in agentcore.PLAN if s.evaluator == "Builtin.Faithfulness"))
    client = boto3.client("bedrock-agentcore", region_name="eu-central-1", aws_access_key_id="x", aws_secret_access_key="x")
    with Stubber(client) as stub:  # validates the request and the answer against the service model
        stub.add_response("evaluate", {"evaluationResults": [{
            "evaluatorArn": "arn:aws:bedrock-agentcore:::evaluator/Builtin.Faithfulness", "evaluatorId": "Builtin.Faithfulness",
            "evaluatorName": "Builtin.Faithfulness", "context": {"spanContext": {"sessionId": session["session_id"]}},
            "value": 0.5, "label": "Partially", "explanation": "x" * 400, "ignoredReferenceInputFields": ["expectedResponse"],
            "tokenUsage": {"inputTokens": 7, "outputTokens": 3, "totalTokens": 10}}]})  # fmt: skip
        [r] = agentcore.score([session], client, time.monotonic() + 60)
        stub.assert_no_pending_responses()
    assert (r["value"], r["passed"], r["labels"], r["ignored"], len(r["explanation"])) == (
        0.5,
        False,
        ["Partially"],
        ["expectedResponse"],
        300,
    )


@pytest.mark.parametrize(
    ("client", "error"),
    [
        (FakeAgentCore(fail=ClientError({"Error": {"Code": "AccessDeniedException", "Message": "no"}}, "Evaluate")), "AccessDeniedException: no"),
        (FakeAgentCore(fail=ClientError({"Error": {"Code": "ThrottlingException", "Message": "slow down"}}, "Evaluate")),
         "ThrottlingException: slow down"),
        (FakeAgentCore(errorCode="ResourceNotFoundException", errorMessage="unknown evaluator"),
         "ResourceNotFoundException: unknown evaluator"),
        (FakeAgentCore(omit=("value", "label")), "no value returned"),  # neither a value nor an error code
    ],
)  # fmt: skip
def test_a_failed_evaluation_marks_its_result_only(client, error):
    session, _ = digest(FakeLLM([[tool("submit_digest", **GOOD)], [text("ok")]]))
    results = agentcore.score([session], client, time.monotonic() + 60, "quickread_faithfulness-abc123")
    assert results and all(r["error"] == error and r["value"] is None and r["passed"] is None for r in results)


def test_a_missing_results_list_is_an_error():
    session, _ = digest(FakeLLM([[tool("submit_digest", **GOOD)], [text("ok")]]))

    class Empty:
        def evaluate(self, **_):
            return {}

    results = agentcore.score([session], Empty(), time.monotonic() + 60, "x")
    assert {r["error"] for r in results} == {"no evaluation results"}


def test_sessions_that_cannot_be_scored_send_nothing_and_say_why():
    held, _ = digest(FakeLLM([[tool("submit_digest", **GOOD)], [text("ok")]]), "sum-002")
    held["reason"] = "held back by the guardrail"
    idle = {"section": "ranking", "case": "ranking", "session_id": "eval-ranking-x", "calls": [], "answer": None, "reason": None,
            "expected": None, "assertions": [], "homemade": {}}  # fmt: skip
    ok, _ = digest(FakeLLM([[tool("submit_digest", **GOOD)], [text("ok")]]), "sum-003")
    client = FakeAgentCore()
    results = agentcore.score([held, idle, ok], client, time.monotonic() + 60)  # no AGENTCORE_EVALUATOR_ID
    why = {(r["case"], r["label"]): r["error"] for r in results}
    assert why[("sum-002", "faithfulness")] == "held back by the guardrail"
    assert why[("ranking", "goal success")] == "the agent was not called"
    assert why[("sum-003", agentcore.CUSTOM)] == "not available (AGENTCORE_EVALUATOR_ID unset)"
    assert why[("sum-003", "faithfulness")] is None
    sent = {r["evaluationInput"]["sessionSpans"][0]["attributes"]["session.id"] for r in client.requests}
    assert sent == {ok["session_id"]} and agentcore.CUSTOM not in {r["evaluatorId"] for r in client.requests}


def test_the_time_limit_stops_sending_and_ends_the_wait():
    session, _ = digest(FakeLLM([[tool("submit_digest", **GOOD)], [text("ok")]]))
    client = FakeAgentCore()
    results = agentcore.score([session], client, time.monotonic() - 1, "x")
    assert client.requests == [] and {r["error"] for r in results} == {"time limit"}
    slow, before = FakeAgentCore(delay=2.0), set(threading.enumerate())
    started = time.monotonic()
    results = agentcore.score([session], slow, time.monotonic() + 0.1, "x")
    assert time.monotonic() - started < 1.9  # the run goes on without waiting for the late answers
    assert slow.requests and {r["error"] for r in results} == {"time limit"}
    late = [t for t in set(threading.enumerate()) - before if t.is_alive()]
    assert late and all(t.daemon for t in late)  # still waiting, but cannot keep the process alive at exit


# ---------------------------------------------------------------- comparison, cost and rows (T006)


def result(case, label, passed, section="summaries", **kw):
    value = None if passed is None else float(passed)
    return {"section": section, "case": case, "evaluator": "e", "label": label, "level": "TRACE", "value": value, "passed": passed,
            "labels": ["Yes"] if passed is not None else [], "explanation": f"why {case}", "tokens_in": 0, "tokens_out": 0,
            "error": None if passed is not None else "time limit", "ignored": [], **kw}  # fmt: skip


def test_pairs_count_agreement_and_list_the_disagreements():
    sessions = [{"section": "summaries", "case": c, "homemade": {"summary faithfulness (judge)": q}}
                for c, q in (("a", True), ("b", False), ("c", True), ("d", False), ("e", True))]  # fmt: skip
    results = [result("a", "faithfulness", True), result("b", "faithfulness", False), result("c", "faithfulness", False),
               result("d", "faithfulness", True), result("e", "faithfulness", None)]  # fmt: skip
    pairs = {p["name"]: p for p in agentcore.pairs(results, sessions)}
    p = pairs["summary faithfulness"]
    assert (p["both_pass"], p["both_fail"], p["only_agentcore_fails"], p["only_quickread_fails"], p["agreement"]) == (
        1,
        1,
        1,
        1,
        0.5,
    )
    assert p["disagreements"] == [{"id": "c", "quickread": True, "agentcore": False, "explanation": "why c"},
                                  {"id": "d", "quickread": False, "agentcore": True, "explanation": "why d"}]  # fmt: skip
    assert pairs["summary key facts, correctness"]["agreement"] is None  # nothing scored on both sides
    assert "podcast faithfulness" not in pairs  # a section that did not run has no pair


def test_cost_rows_and_block():
    builtin = result("a", "faithfulness", True, tokens_in=1000, tokens_out=100)
    custom = result("a", agentcore.CUSTOM, True, tokens_in=2000, tokens_out=200)
    judge_usd = metering.cost({judge.DEFAULT_JUDGE: [2000, 200]}, {})
    assert agentcore.cost([builtin, custom]) == pytest.approx(1000 * 0.0024 / 1000 + 100 * 0.012 / 1000 + 0.0015 + judge_usd)
    sessions = [{"section": "summaries", "case": "a", "homemade": {"summary faithfulness (judge)": True}}]
    b = agentcore.block([builtin, custom, result("b", "faithfulness", None)], sessions, 12.34, {"seconds": 5.67, "usd": 0.12345})
    assert (
        b["pass_rule"] == "value >= 1.0" and b["judge_model"] == judge.DEFAULT_JUDGE and b["time_limit_s"] == agentcore.TIME_LIMIT
    )
    assert b["usage"] == {"tokens_in": 3000, "tokens_out": 300, "cost_usd": round(agentcore.cost([builtin, custom]), 4), "seconds": 12.3,
                          "judge_seconds": 5.7, "judge_cost_usd": 0.1235}  # fmt: skip
    rows = {
        name: (value, note)
        for name, value, op, bar, note in agentcore.rows(b)
        if op == ">=" and bar == 0 and name.endswith("(info)")
    }
    assert len(rows) == len(agentcore.rows(b))  # informational only: never a bar
    assert rows["agentcore summaries faithfulness (info)"] == (1.0, "1 scored")
    assert rows["agentcore agreement summary faithfulness (info)"] == (1.0, "")
    assert rows["agentcore scored (info)"] == (round(2 / 3, 4), "2 of 3")
    assert rows["agentcore cost usd (info)"][0] == b["usage"]["cost_usd"] and rows["agentcore seconds (info)"][0] == 12.3
    assert "agentcore summaries correctness (info)" not in rows  # nothing scored
    assert agentcore.rows(agentcore.block([], [], 0.0, {"seconds": 0.0, "usd": 0.0})) == []
