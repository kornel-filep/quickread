"""Live quality judge (specs/007-live-quality-evals): sampling, sources, scores, skips. Fake judge, moto DynamoDB."""

import json
import logging

import pytest

from quickread import collect, digest as dg, judge

DAY = "2026-11-26"


def stored_item(n, summary=None):
    return {"title": f"Story {n}", "url": f"https://news.example/{n}", "source": "Example", "topic": "Rust",
            "summary": summary or f"Story {n} shipped.", "reason": "You follow Rust.", "excerpt": f"Excerpt {n} says 42."}  # fmt: skip


class FakeJudge:
    """Records what the judge saw; says 'unsupported' for any summary containing 'invented'."""

    def __init__(self):
        self.items = []
        self.model = None

    def converse(self, **kw):
        self.model = kw["modelId"]
        self.items = json.loads(kw["messages"][0]["content"][0]["text"].split("\n", 1)[1])
        out = [{"i": it["i"], "supported": "invented" not in it["summary"], "facts_kept": 0, "why": "claim not in source"}
               for it in self.items]  # fmt: skip
        msg = {
            "role": "assistant",
            "content": [{"toolUse": {"toolUseId": "t", "name": "record_verdicts", "input": {"verdicts": out}}}],
        }
        return {"output": {"message": msg}, "stopReason": "tool_use"}


@pytest.fixture
def llm(aws, monkeypatch):
    fake = FakeJudge()
    monkeypatch.setattr(judge.agents, "client", lambda: fake)
    monkeypatch.setattr(judge.daily, "today", lambda: DAY)
    monkeypatch.setattr(collect, "fetch", lambda url, accept="*/*": f"<p>Full text of {url}.</p>".encode())
    return fake


def metrics(capsys):
    return [json.loads(line) for line in capsys.readouterr().out.splitlines() if line.startswith('{"_aws"')]


def test_scores_a_sample_and_prints_metrics(llm, capsys, caplog, monkeypatch):
    items = [stored_item(n) for n in range(8)]
    items[0]["summary"] = "Story 0 invented a moon base."
    items[1]["summary"] = "Story 1 shipped 7 times."  # 7 is in no source
    dg.store(DAY, {"intro": "Hi", "items": items, "fallback": False})
    picks = []
    monkeypatch.setattr(judge.random, "sample", lambda pop, k: picks.append(k) or pop[:k])  # the first 5, deterministic
    with caplog.at_level(logging.WARNING):
        out = judge.handler({})

    assert picks == [5] and out["status"] == "scored" and out["judged"] == 5 and llm.model == judge.JUDGE_MODEL
    assert [it["title"] for it in llm.items] == [f"Story {n}" for n in range(5)]
    first = llm.items[0]
    assert first["source_text"] == "Excerpt 0 says 42.\nFull text of https://news.example/0."  # excerpt + refetched article
    assert first["key_facts"] == []

    [m] = metrics(capsys)
    names = {x["Name"]: x["Unit"] for x in m["_aws"]["CloudWatchMetrics"][0]["Metrics"]}
    assert names == {"LiveJudged": "Count", "LiveUnsupported": "Count", "LiveFaithfulness": "None", "LiveNumbersInSource": "None"}
    assert (m["LiveJudged"], m["LiveUnsupported"], m["LiveFaithfulness"], m["LiveNumbersInSource"], m["day"]) == (
        5,
        1,
        0.8,
        0.8,
        DAY,
    )
    assert out["faithfulness"] == 0.8
    assert "unsupported summary https://news.example/0: claim not in source" in caplog.text
    assert "numbers not in source https://news.example/1: ['7']" in caplog.text


def test_small_digest_is_judged_whole_and_dead_links_keep_the_excerpt(llm, monkeypatch, capsys):
    def dead(url, accept="*/*"):
        raise OSError("connection refused")

    monkeypatch.setattr(collect, "fetch", dead)
    old = stored_item(1)
    del old["excerpt"]  # stored before this feature
    dg.store(DAY, {"intro": "Hi", "items": [stored_item(0), old], "fallback": False})
    assert judge.handler({})["judged"] == 2
    by_title = {it["title"]: it["source_text"] for it in llm.items}
    assert by_title == {"Story 0": "Excerpt 0 says 42.", "Story 1": ""}
    assert metrics(capsys)[0]["LiveFaithfulness"] == 1.0


@pytest.mark.parametrize(
    ("digest", "reason"),
    [(None, "no digest"), ({"intro": "x", "items": [stored_item(1)], "fallback": True}, "fallback digest"),
     ({"intro": "Nothing new.", "items": [], "fallback": False}, "empty digest")],
)  # fmt: skip
def test_skips_publish_nothing(llm, capsys, digest, reason):
    if digest:
        dg.store(DAY, digest)
    assert judge.handler({}) == {"status": "skipped", "day": DAY, "reason": reason, "agreement": {"n": 0}}
    assert metrics(capsys) == [] and llm.items == []


def test_agreement_runs_even_when_faithfulness_skips(llm, monkeypatch):
    seen = []
    monkeypatch.setattr(judge.agreement, "run", lambda day, client, model: seen.append((day, client, model)) or
                        {"n": 3, "agreement": 1.0, "both_up": 3})  # fmt: skip
    out = judge.handler({})
    assert out["reason"] == "no digest" and out["agreement"] == {"n": 3, "agreement": 1.0}
    assert seen == [(DAY, llm, judge.JUDGE_MODEL)]


def test_rescores_an_explicit_day(llm):
    dg.store("2026-11-20", {"intro": "Hi", "items": [stored_item(1)], "fallback": False})
    assert judge.handler({"day": "2026-11-20"})["day"] == "2026-11-20"
    assert judge.handler({"day": "2026-11-21"})["reason"] == "no digest"


@pytest.mark.parametrize("day", ["yesterday", "2026-11-26T00:00", 20261126, ["2026-11-26"]])
def test_rejects_a_bad_day_before_any_call(llm, day):
    with pytest.raises(ValueError, match="YYYY-MM-DD"):
        judge.handler({"day": day})
    assert llm.items == []


def test_ledger_keeps_each_verdict_and_the_day(llm, ledger_bucket, monkeypatch):
    items = [stored_item(n) for n in range(3)]
    items[0]["summary"] = "Story 0 invented a moon base."
    dg.store(DAY, {"intro": "Hi", "items": items, "fallback": False})
    monkeypatch.setattr(judge.random, "sample", lambda pop, k: pop[:k])
    judge.handler({})
    recs = ledger_bucket("live_judge")
    assert [(r["subject"], r.get("passed"), r.get("codes")) for r in recs] == [
        ("https://news.example/0", False, ["unsupported"]),
        ("https://news.example/1", True, []),
        ("https://news.example/2", True, []),
        ("daily", None, None),
    ]
    assert recs[0]["detail"] == "claim not in source" and recs[0]["judge_model"] == judge.JUDGE_MODEL
    assert recs[-1]["score"] == round(2 / 3, 3) and recs[-1]["metrics"]["LiveJudged"] == 3
