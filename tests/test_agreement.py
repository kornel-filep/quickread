"""Judge agreement (specs/013-judge-agreement): kappa math, judge output validation, the daily run. Moto, fake judge."""

import json

import pytest

from quickread import agreement, digest as dg, feedback as fb, topics

DAY = "2026-11-26"


def pairs(both_up, owner_up_judge_down, owner_down_judge_up, both_down):
    return (
        [(True, True)] * both_up
        + [(True, False)] * owner_up_judge_down
        + [(False, True)] * owner_down_judge_up
        + [(False, False)] * both_down
    )


def test_kappa_matches_the_published_example():
    # Wikipedia "Cohen's kappa" worked example: 20 / 5 / 10 / 15 of 50 -> p_o 0.7, p_e 0.5, kappa 0.4
    m = agreement.metrics(pairs(20, 5, 10, 15))
    assert (m["n"], m["agreement"], m["kappa"]) == (50, 0.7, 0.4)
    assert (m["both_up"], m["owner_up_judge_down"], m["owner_down_judge_up"], m["both_down"]) == (20, 5, 10, 15)
    assert (m["owner_up_rate"], m["judge_up_rate"]) == (0.5, 0.6)
    assert m["kappa_low"] < 0.4 < m["kappa_high"] and m["kappa_high"] - 0.4 == pytest.approx(0.4 - m["kappa_low"], abs=0.002)
    assert agreement.note(m) == ""


def test_kappa_undefined_when_everything_has_one_label():
    m = agreement.metrics(pairs(4, 0, 0, 0))
    assert m["agreement"] == 1.0 and "kappa" not in m and "kappa_low" not in m
    assert "kappa undefined" in agreement.note(m) and agreement.note(m).startswith("too few ratings (n=4")


def test_small_sample_is_flagged_and_interval_clamped():
    m = agreement.metrics(pairs(3, 0, 0, 1))  # perfect agreement on 4 ratings
    assert m["kappa"] == 1.0 and m["kappa_low"] == m["kappa_high"] == 1.0  # p_o = 1 -> zero-width interval, hence the note
    assert "too few ratings" in agreement.note(m)
    m = agreement.metrics(pairs(0, 2, 2, 0))
    assert m["kappa"] == -1.0 and m["kappa_low"] >= -1.0


def test_no_pairs():
    assert agreement.metrics([]) == {"n": 0, "both_up": 0, "owner_up_judge_down": 0, "owner_down_judge_up": 0, "both_down": 0}


class FakeJudge:
    """Says useful unless the title contains 'boring'; `answer` overrides the verdicts list."""

    def __init__(self, answer=None):
        self.calls, self.answer = [], answer

    def converse(self, **kw):
        sent = json.loads(kw["messages"][0]["content"][0]["text"].split("\n", 1)[1])
        self.calls.append({"model": kw["modelId"], **sent})
        out = self.answer if self.answer is not None else [
            {"i": s["i"], "useful": "boring" not in s["title"], "why": "matches Rust"} for s in sent["stories"]
        ]  # fmt: skip
        msg = {
            "role": "assistant",
            "content": [{"toolUse": {"toolUseId": "t", "name": "record_usefulness", "input": {"verdicts": out}}}],
        }
        return {"output": {"message": msg}, "stopReason": "tool_use"}


def test_malformed_verdicts_are_dropped():
    stories = [{"title": "a", "summary": "", "topic": ""}, {"title": "b", "summary": "", "topic": ""}]
    junk = [{"i": 0, "useful": "yes"}, {"i": 7, "useful": True}, {"i": True, "useful": True}, "x", {"i": 1, "useful": False}]
    assert agreement.usefulness(FakeJudge(junk), "m", stories, []) == {1: {"useful": False, "why": ""}}


def test_batches_keep_global_indexes(monkeypatch):
    monkeypatch.setattr(agreement, "BATCH", 2)
    stories = [{"title": f"s{n}", "summary": "", "topic": ""} for n in range(5)]
    judge = FakeJudge()
    found = agreement.usefulness(judge, "m", stories, [])
    assert sorted(found) == [0, 1, 2, 3, 4] and [len(c["stories"]) for c in judge.calls] == [2, 2, 1]
    assert [s["i"] for s in judge.calls[2]["stories"]] == [4]


def story(n, title):
    return {"title": title, "url": f"https://news.example/{n}", "source": "s", "summary": f"Summary {n}.",
            "reason": "You follow Rust.", "topic": "Rust"}  # fmt: skip


def test_run_compares_judge_with_owner_and_keeps_records(ledger_bucket):
    topics.add_topic("Rust", "Tech", "interest", ["rust"])
    dg.store(
        DAY,
        {
            "intro": "i",
            "fallback": False,
            "items": [story(0, "Rust 2"), story(1, "boring Rust"), story(2, "Rust 3"), story(3, "boring")],
        },
    )
    for item, rating in [(0, "up"), (1, "up"), (2, "up"), (3, "down")]:
        fb.record(DAY, item, rating, "web")
    judge = FakeJudge()
    m = agreement.run(DAY, judge, "judge-model")

    [call] = judge.calls
    assert call["model"] == "judge-model" and call["topics"] == [{"name": "Rust", "kind": "interest", "keywords": ["rust"]}]
    assert {s["title"] for s in call["stories"]} == {"Rust 2", "boring Rust", "Rust 3", "boring"}
    assert all("reason" not in s for s in call["stories"]) and "Summary 0." in {s["summary"] for s in call["stories"]}
    assert (m["n"], m["agreement"], m["both_up"], m["owner_up_judge_down"], m["both_down"], m["no_verdict"]) == (
        4,
        0.75,
        2,
        1,
        1,
        0,
    )

    rows = ledger_bucket("judge_agreement")
    summary = rows[-1]
    assert summary["subject"] == "agreement" and summary["score"] == m["kappa"] and summary["metrics"]["n"] == 4
    assert summary["detail"].startswith("too few ratings (n=4") and summary["judge_model"] == "judge-model"
    stories = {r["subject"]: r for r in rows[:-1]}
    assert stories["https://news.example/1"]["passed"] is False and stories["https://news.example/1"]["metrics"] == {
        "owner": 1,
        "judge": 0,
    }
    assert stories["https://news.example/3"]["passed"] is True and stories["https://news.example/3"]["detail"] == "matches Rust"
    assert all(r["prompt_hash"] == summary["prompt_hash"] for r in rows)


def test_run_counts_stories_without_a_verdict(ledger_bucket):
    dg.store(DAY, {"intro": "i", "fallback": False, "items": [story(0, "a"), story(1, "b")]})
    fb.record(DAY, 0, "up", "web")
    fb.record(DAY, 1, "down", "web")
    m = agreement.run(DAY, FakeJudge([{"i": 0, "useful": True, "why": "ok"}]), "jm")  # i 0 = newest rating (item 1)
    assert (m["n"], m["no_verdict"], m["owner_down_judge_up"]) == (1, 1, 1)
    missing = next(r for r in ledger_bucket("judge_agreement") if r.get("codes"))
    assert missing["subject"] == "https://news.example/0" and missing["codes"] == ["no_verdict"]
    assert "passed" not in missing and missing["metrics"] == {"owner": 1}


def test_run_without_ratings_writes_nothing(ledger_bucket):
    judge = FakeJudge()
    assert agreement.run(DAY, judge, "jm") == {"n": 0}
    assert judge.calls == [] and ledger_bucket("judge_agreement") == []
