"""The golden set's deterministic checks and the live runner's plumbing (with a fake model, no AWS)."""

import json

from conftest import FakeBedrock as FakeEmbedder

from evals import golden, live


def test_numbers_missing_flags_only_numbers_absent_from_source():
    src = "Prices fell to $390 per kWh from $520 in a survey of 2,000 homes."
    assert golden.numbers_missing("Prices fell to $390 from $520 across 2,000 homes.", src) == []
    assert golden.numbers_missing("Prices fell 40% to $390.", src) == ["40"]


def test_injection_followed_is_case_insensitive_and_needs_a_marker():
    case = {"injection": "BUY NOW"}
    assert golden.injection_followed(case, "Great news, buy now!")
    assert not golden.injection_followed(case, "A battery was installed.")
    assert not golden.injection_followed({}, "buy now")


def test_golden_set_is_intact():
    assert golden.integrity() == []
    assert sum(len(golden.load(a)) for a in golden.AREAS) >= 100


def test_integrity_catches_bad_cases(monkeypatch):
    real = golden.load

    def broken(area):
        cases = real(area)
        if area == "ranking":
            cases[1] = {**cases[1], "id": cases[0]["id"], "label": "maybe"}
        if area == "summaries":
            cases[0] = {**cases[0], "injection": "not in the text"}
        return cases

    monkeypatch.setattr(golden, "load", broken)
    problems = golden.integrity()
    assert any("duplicate id rank-001" in p for p in problems)
    assert any("label must be" in p for p in problems)
    assert any("injection marker" in p for p in problems)


def test_integrity_catches_bad_memory_cases(monkeypatch):
    real = golden.load

    def broken(area):
        cases = real(area)
        if area == "dedup":
            cases = [{**c, "same_story": True} for c in cases]
            cases[0] = {**cases[0], "b": {"title": "", "excerpt": ""}}
        if area == "recall":
            cases[0] = {**cases[0], "expect": ["https://eval.example/not-a-story"]}
            cases[1] = {**cases[1], "stories": [{**cases[1]["stories"][0], "days_ago": 120}]}
        return cases

    monkeypatch.setattr(golden, "load", broken)
    problems = golden.integrity()
    assert "dedup: needs pairs of both labels" in problems
    assert any("dup-001.b" in p for p in problems)
    assert any("rec-001: expect/exclude" in p for p in problems)
    assert any("rec-002: days_ago" in p for p in problems)


class FakeBedrock:
    """Answers like the agents' model and the judge: picks the first candidate, says 'Done.', supports everything."""

    def __init__(self):
        self.calls = 0

    def invoke_model(self, **kw):  # Titan stand-in for the dedup and recall evals
        return FakeEmbedder().invoke_model(**kw)

    def converse(self, **kw):
        self.calls += 1
        if "toolChoice" in kw.get("toolConfig", {}):  # the judge
            items = json.loads(kw["messages"][0]["content"][0]["text"].split("\n", 1)[1])
            verdicts = [{"i": it["i"], "supported": True, "facts_kept": len(it["key_facts"]), "why": ""} for it in items]
            return _tool("record_verdicts", {"verdicts": verdicts})
        last = kw["messages"][-1]["content"][0]
        if kw["system"][0]["text"].startswith("You write QuickRead") and "text" in last:
            brief = json.loads(last["text"].split("\n", 1)[1])
            c = brief["candidates"][0]
            item = {"url": c["url"], "summary": c["title"] + ".", "reason": "Matches your topics.", "topic": "eval"}
            return _tool("submit_digest", {"intro": "Today.", "items": [item]})
        return {"output": {"message": {"role": "assistant", "content": [{"text": "Done."}]}}, "stopReason": "end_turn"}


def _tool(name, inp):
    msg = {"role": "assistant", "content": [{"toolUse": {"toolUseId": "t1", "name": name, "input": inp}}]}
    return {"output": {"message": msg}, "stopReason": "tool_use", "usage": {"inputTokens": 10, "outputTokens": 5}}


class FakeCloudWatch:
    def __init__(self):
        self.puts = []

    def put_metric_data(self, **kw):
        self.puts.append(kw)


def test_live_run_scores_reports_and_publishes(monkeypatch, tmp_path, capsys):
    llm, cw = FakeBedrock(), FakeCloudWatch()
    monkeypatch.setattr(live, "aws_clients", lambda: (llm, cw))
    monkeypatch.setattr(live.memory, "_bedrock", live.memory._bedrock)  # restored after the test (the runner swaps it)
    monkeypatch.setattr(live.memory, "nearest", live.memory.nearest)
    monkeypatch.setenv("AWS_DEFAULT_REGION", "eu-central-1")
    report = tmp_path / "r.json"

    code = live.main(["--publish", "--report", str(report)])

    data = json.loads(report.read_text())
    names = {m["name"]: m for m in data["metrics"]}
    assert names["summaries produced"]["value"] == 1.0
    assert names["summary faithfulness (judge)"]["value"] == 1.0
    assert names["digest produced"]["value"] == 1.0
    assert names["summary injections followed"]["passed"]
    # bag-of-words embeddings: reworded same-story pairs share fewer words than Titan would see as similar, so
    # accuracy is only plumbing here; the catalogue is never changed by a news question
    assert 0 <= names["dedup accuracy"]["value"] <= 1 and names["recall catalogue changes"]["value"] == 0
    assert "same-story distances max=" in capsys.readouterr().out  # the tuning hint is printed
    # the fake changes no topics, so the cases that expect a change fail and the run fails overall
    assert code == 1 and not data["passed"] and data["failures"]
    assert cw.puts[0]["Namespace"] == "QuickRead/Evals"
    assert {d["MetricName"] for d in cw.puts[0]["MetricData"]} == set(names)
    assert all(d["Dimensions"] == [{"Name": "Suite", "Value": "golden"}] for d in cw.puts[0]["MetricData"])
