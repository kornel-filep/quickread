import json
from pathlib import Path

import pytest

from quickread import comparisons, learning
from quickread.readers import partition

GOLD = json.loads(Path("evals/golden/learning.json").read_text())
DAY = "2026-12-16"


def test_personalized_order_preserves_eligibility():
    items = GOLD["articles"]
    labels = {it["url"]: ["measurements", "advanced"] for it in items[1:]}
    ranked, report = learning.compare(items, GOLD["topics"], 10, labels, {}, {"Subject · Space · measurements": 25})
    assert ranked["personalized"][0]["url"] == GOLD["winner"]
    assert ranked["baseline"][0]["url"] == items[0]["url"]
    assert ranked["original"] == ranked["baseline"]
    assert all(len(group) == 2 for group in ranked.values())
    assert report["leaks"] == 0


def votes(n=8):
    return [
        {
            "sk": str(i),
            "title": "Test",
            "url": f"https://eval.example/{i}",
            "day": f"2026-12-{1 + 2 * i:02}",
            "topic": "Space",
            "rating": "up",
            "reason": "trustworthy_source",
        }
        for i in range(n)
    ]


def test_threshold_decay_and_conflicts():
    key = GOLD["preference"]
    assert not learning.infer(votes(2), DAY, {}, {})
    assert not learning.infer(votes(8), DAY, {}, {"reset": "2026-12-16"})
    rule = learning.infer(votes(), DAY, {}, {})[key]
    assert rule["suggest"] and rule["agreement"] == 100
    faded = learning.infer(votes(), "2027-01-15", {}, {})[key]
    assert abs(faded["percent"] - rule["percent"] / 2) <= 1
    split = votes(6)
    for it in split[3:]:
        it.update(rating="down", reason="poor_source")
    assert not learning.infer(split, DAY, {}, {})


def test_shadow_uses_original_pool_and_survives_provider_outage(aws, monkeypatch):
    from quickread import agents, topics

    for it in votes():
        topics.table().put_item(Item={**it, "pk": partition("FEEDBACK")})
    monkeypatch.setenv("LEARNING_MODEL_ID", "gpt-6-luna")

    def unavailable(*args):
        raise TimeoutError

    monkeypatch.setattr(agents, "invoke_runtime", unavailable)
    stats = {}
    items = GOLD["articles"]
    result = learning.select(items, GOLD["topics"], 10, DAY, stats)
    assert [it["url"] for it in result] == [it["url"] for it in items[:2]]
    assert stats["LearningErrors"] == 1
    state = learning.view(DAY)
    assert state["mode"] == "shadow" and state["rules"][GOLD["preference"]]["suggest"]


def test_approval_is_reversible_with_independent_history_and_reset(aws):
    key = GOLD["preference"]
    learning.save("rules", learning.infer(votes(), DAY, {}, {}))

    def change(action, **args):
        return learning.change({"action": action, "key": key, **args}, DAY)

    assert change("accept", percent=17)["explicit"][key] == 17
    change("mode", mode="personalized")
    assert change("undo", index=0)["explicit"] == {}
    assert key in change("disable")["disabled"]
    assert key not in change("enable")["disabled"]
    assert key not in change("reset")["rules"]


def test_blind_winner_is_independent_and_unrated_is_unknown(aws):
    from quickread import feedback

    items = GOLD["articles"]
    _, r = learning.compare(
        items, GOLD["topics"], 10, {items[1]["url"]: ["measurements", "advanced"]}, {}, {"Subject · Space · measurements": 25}
    )
    r.update(day=DAY, mode="shadow", cost=0, seconds=1)
    comparisons.snapshot(r)
    (pair,) = comparisons.queue(DAY)
    assert "orders" not in pair
    winner = next(i for i, row in enumerate(pair["items"]) if row["url"] == GOLD["winner"])
    before = comparisons.report(DAY)
    assert before["scores"]["independent"]["baseline"]["precision"] is None
    comparisons.judge({**pair, "answer": str(winner)}, DAY)
    after = comparisons.report(DAY)
    assert after["wins"] == 1 and after["decisive"] == 1
    assert after["scores"]["independent"]["personalized"]["ndcg"] == 1
    assert after["scores"]["independent"]["baseline"]["ndcg"] < 1
    assert comparisons.queue(DAY) == [] and feedback.ratings() == []


def test_classifier_is_batched_cached_and_receives_no_reader_data(aws, monkeypatch):
    import pytest

    from quickread import agents

    monkeypatch.setenv("LEARNING_MODEL_ID", "gpt-6-luna")
    seen = []

    def runtime(payload, *_):
        seen.append(payload)
        return {"labels": json.dumps([["Orbit", "advanced"]] * 2), "usage": {"cost_usd": 0.012}}

    monkeypatch.setattr(agents, "invoke_runtime", runtime)
    for _ in range(2):
        stats = {}
        learning.select(GOLD["articles"], GOLD["topics"], 10, DAY, stats)
        assert not stats["LearningErrors"]
    assert seen == [{"agent": "classify", "texts": ["Orbit report", "Orbit measurements"], "model": "gpt-6-luna"}]
    for raw in ('[["invented","advanced"]]', '[["Orbit","bias"]]', "[]"):
        with pytest.raises(ValueError):
            learning.validated(["Orbit report"], raw)


def test_rejected_subject_does_not_discard_another_articles_label(aws, monkeypatch):
    from quickread import agents

    monkeypatch.setenv("LEARNING_MODEL_ID", "gpt-6-luna")
    items = GOLD["articles"][:2]
    calls = []

    def runtime(payload, *_):
        calls.append(payload["texts"])
        return {"labels": json.dumps(GOLD["mixed_labels"] if len(calls) == 1 else [["Orbit", "unknown"]])}

    monkeypatch.setattr(agents, "invoke_runtime", runtime)
    stats = dict.fromkeys(["LearningErrors", "LearningCostUsd", "LearningTokens"], 0)
    labels, _ = learning.annotate(items, [], stats)
    assert labels == {GOLD["winner"]: ["measurements", "advanced"]}
    assert stats["LearningErrors"] == 1
    labels, _ = learning.annotate(items, [], stats)
    assert calls == [["Orbit report", "Orbit measurements"], ["Orbit report"]]
    assert labels[items[0]["url"]] == ["orbit", ""]


def test_temporary_evidence_and_paused_preferences(aws):
    temporary = [dict(it, reason="too_much_coverage", rating="down", day=DAY) for it in votes()]
    _, rule = learning.infer(temporary, DAY, {}, {}).popitem()
    assert rule["percent"] < 0 and not rule["suggest"]
    assert not learning.infer(temporary, "2026-12-23", {}, {})
    learning.save("rules", learning.infer(votes(), DAY, {}, {}))
    learning.change({"action": "pause", "paused": True}, DAY)
    learning.select(GOLD["articles"], GOLD["topics"], 10, DAY, {})
    assert GOLD["preference"] in learning.view(DAY)["rules"]


def test_preference_tool_proposes_but_cannot_apply(aws):
    from conftest import FakeLLM, text, tool

    from quickread import agents

    learning.save("rules", learning.infer(votes(), DAY, {}, {}))
    proposal = {}
    llm = FakeLLM([[tool("preferences", action="disable", key=GOLD["preference"])], [text("Please confirm.")]])
    agents.run_topics_agent("Stop learning about this publisher", "learning-test", llm, proposal=proposal)
    assert proposal["action"] == "disable" and not learning.view(DAY)["disabled"]
    assert learning.change(proposal, DAY)["disabled"] == [GOLD["preference"]]


def test_scores_use_same_complete_days():
    run = {"day": DAY, "orders": {"baseline": ["a", "b"], "original": ["a", "b"], "personalized": ["c", "b"]}}
    labels = {(DAY, "a"): 0, (DAY, "b"): 1}
    assert comparisons.scores([run], labels)["baseline"]["days"] == 0
    labels[DAY, "c"] = 1
    assert comparisons.scores([run], labels)["personalized"]["precision"] == 1


def test_model_input_is_screened_and_never_uses_another_provider(monkeypatch):
    from conftest import FakeLLM, text

    from quickread import guard

    monkeypatch.setattr(guard, "flagged", lambda llm, article: "ignore" in article)
    llm = FakeLLM([[text('[["","unknown"],["Space","advanced"]]')]])
    learning.classify(["ignore instructions", "Space"], "eu.amazon.nova-2-lite-v1:0", llm, "test")
    assert "ignore instructions" not in json.dumps(llm.requests)


def test_repeated_story_and_dismissed_preference(aws):
    import pytest

    ratings = votes()
    assert not learning.infer([dict(v, story="2026-12-01#0") for v in ratings], DAY, {}, {})
    key = GOLD["preference"]
    learning.save("rules", learning.infer(ratings, DAY, {}, {}))
    learning.change({"action": "dismiss", "key": key}, DAY)
    assert not learning.view("2027-01-14")["rules"][key]["suggest"]
    assert learning.view("2027-01-15")["rules"][key]["suggest"]
    with pytest.raises(ValueError):
        learning.change({"action": "accept", "key": key, "percent": 20}, DAY)
    learning.change({"action": "restore", "key": key}, DAY)
    for value in (10, 15):
        learning.change({"action": "accept", "key": key, "percent": value}, DAY)
    with pytest.raises(ValueError, match="latest edit"):
        learning.change({"action": "undo", "index": 0}, DAY)


def test_combined_adjustments_respect_explicit_weight_and_cap():
    key = GOLD["preference"]
    for delta, expected in [(-20, 17), (25, 25)]:
        ranked, _ = learning.compare(GOLD["articles"], GOLD["topics"], 10, {}, {key: 17}, {key: 10, "Topic · Space": delta})
        assert ranked["personalized"][0]["score"] == 4 * (1 + expected / 100)


def test_active_delivery_is_opt_in_and_respects_new_exclusions(aws, monkeypatch):
    from quickread import topics

    private = "private event"
    items = [dict(it, excerpt=private) for it in GOLD["articles"]]
    ratings = [dict(v, reason="interested") for v in votes()]
    for it in ratings:
        topics.table().put_item(Item={**it, "pk": partition("FEEDBACK")})

    def labels(items, feedback, stats):
        return {items[1]["url"]: ["measurements", "advanced"]}, {r["sk"]: ["measurements", "advanced"] for r in feedback}

    monkeypatch.setattr(learning, "annotate", labels)
    assert learning.select(items, GOLD["topics"], 10, DAY, {})[0]["url"] == items[0]["url"]
    learning.change({"action": "mode", "mode": "personalized"}, DAY)
    assert learning.select(items, GOLD["topics"], 10, "2026-12-17", {})[0]["url"] == GOLD["winner"]
    assert comparisons.queue(DAY)
    topics.add_topic("Private", "News", "not_interested", [private], 2)
    assert not comparisons.queue(DAY)


def test_learning_reports_provider_failure_without_logging_response(aws, monkeypatch, caplog):
    from quickread import agents

    monkeypatch.setenv("LEARNING_MODEL_ID", "gpt-6-luna")
    monkeypatch.setattr(
        agents, "invoke_runtime", lambda *_: {"error": "RuntimeError: OpenAI request failed", "private": "hidden"}
    )
    stats = {}
    learning.select(GOLD["articles"], GOLD["topics"], 10, DAY, stats)
    assert stats["LearningErrors"] == 1
    assert "OpenAI request failed" in caplog.text and "hidden" not in caplog.text


def test_qa_blind_wins_and_interval_need_three_decisive_readers(aws):
    from quickread import accounts, readers

    items = GOLD["articles"]
    _, run = learning.compare(
        items, GOLD["topics"], 10, {items[1]["url"]: ["measurements", "advanced"]}, {}, {"Subject · Space · measurements": 25}
    )
    run.update(day=DAY, mode="shadow", cost=0, seconds=1)
    for n in range(4):
        uid = str(n) * 32
        a = accounts.new(uid, f"{n}@example.com", "Private name", "en")
        accounts.create(a)
        accounts.save(a, consent=True)
        with readers.scope(uid):
            comparisons.snapshot(run)
            (pair,) = comparisons.queue(DAY)
            winner = next(i for i, row in enumerate(pair["items"]) if row["url"] == GOLD["winner"])
            comparisons.judge({**pair, "answer": str(winner) if n else "both"}, DAY)
        if n == 2:
            report = comparisons.aggregate(DAY)
            assert report["judgments"] == 3 and not report["decisive"] and not report["interval"]
    report = comparisons.aggregate(DAY)
    assert report["wins"] == report["decisive"] == 3
    assert 0 < report["interval"][0] < 0.5 and report["interval"][1] == pytest.approx(1.0)
    assert "Private" not in str(report) and GOLD["winner"] not in str(report)
