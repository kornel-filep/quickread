"""Judge agreement (specs/015-judge-agreement): kappa math, judge output validation, the daily run. Moto, fake judge."""

import json

import pytest

from quickread import agreement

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
    assert agreement.usefulness(FakeJudge(junk), "m", stories) == {1: {"useful": False, "why": ""}}


def test_batches_keep_global_indexes(monkeypatch):
    monkeypatch.setattr(agreement, "BATCH", 2)
    stories = [{"title": f"s{n}", "summary": "", "topic": ""} for n in range(5)]
    judge = FakeJudge()
    found = agreement.usefulness(judge, "m", stories)
    assert sorted(found) == [0, 1, 2, 3, 4] and [len(c["stories"]) for c in judge.calls] == [2, 2, 1]
    assert [s["i"] for s in judge.calls[2]["stories"]] == [4]


def story(n, title):
    return {"title": title, "url": f"https://news.example/{n}", "source": "s", "summary": f"Summary {n}.",
            "reason": "You follow Rust.", "topic": "Rust"}  # fmt: skip


def test_run_compares_judge_to_consenting_readers_without_private_details(ledger_bucket):
    rated = [
        {**story(i, title), "day": DAY, "rating": rating}
        for i, (title, rating) in enumerate([("Rust 2", "up"), ("boring Rust", "up"), ("Rust 3", "up"), ("boring", "down")])
    ]
    judge = FakeJudge()
    m = agreement.run(DAY, judge, "judge-model", rated)
    [call] = judge.calls
    assert call["model"] == "judge-model" and "topics" not in call
    assert all(set(s) == {"i", "title", "excerpt"} for s in call["stories"])
    assert (m["n"], m["agreement"], m["both_up"], m["owner_up_judge_down"], m["both_down"], m["no_verdict"]) == (
        4,
        0.75,
        2,
        1,
        1,
        0,
    )
    [summary] = ledger_bucket("judge_agreement")
    assert summary["subject"] == "agreement" and summary["score"] == m["kappa"] and summary["metrics"]["n"] == 4
    assert "news.example" not in str(summary) and "Rust" not in str(summary)


def test_run_counts_stories_without_a_verdict(ledger_bucket):
    rated = [{**story(i, "a"), "day": DAY, "rating": "down"} for i in range(2)]
    m = agreement.run(DAY, FakeJudge([{"i": 0, "useful": True, "why": "ok"}]), "jm", rated)
    assert (m["n"], m["no_verdict"], m["owner_down_judge_up"]) == (1, 1, 1)
    assert ledger_bucket("judge_agreement") == []


def test_run_without_ratings_writes_nothing(ledger_bucket):
    judge = FakeJudge()
    assert agreement.run(DAY, judge, "jm", []) == {"n": 0}
    assert judge.calls == [] and ledger_bucket("judge_agreement") == []
