from contextvars import Context

import pytest

from quickread import comparisons, digest, feedback, learning, memory, readers, stories, topics

DAY = "2026-12-17"
ITEM = {"title": "Shared article", "url": "https://eval.example/same", "summary": "First reader only.", "topic": "One"}


def test_storage_requires_identity_and_never_uses_another_readers_history(aws):
    with pytest.raises(PermissionError):
        Context().run(topics.list_topics)
    topics.add_topic("Space", "Science", "interest", ["moon"])
    digest.store(DAY, {"items": [ITEM]})
    digest.mark_sent([ITEM["url"]])
    feedback.record(DAY, 0, "up", "web")
    stories.action({"day": DAY, "item": 0, "action": "follow"}, DAY)
    learning.save("settings", {"mode": "personalized"})
    comparisons.snapshot({"day": DAY, "orders": {"baseline": ["a"], "personalized": ["b"]}, "mode": "shadow"})
    memory.remember([ITEM], {}, DAY)
    with readers.scope("b" * 32):
        assert not topics.list_topics() and not topics.history()
        with pytest.raises(topics.TopicError):
            topics.undo_last_change()
        assert not digest.get(DAY) and not digest.recent_days()
        assert not digest.already_sent([ITEM["url"]])
        assert not feedback.ratings() and not list(stories.rows("FOLLOW"))
        assert not learning.load("settings") and comparisons.recent(DAY) == ([], {})
        assert not memory.search("Shared")
        topics.add_topic("Space", "Travel", "interest", ["flight"])
        digest.store(DAY, {"items": [{**ITEM, "summary": "Second reader only."}]})
        feedback.record(DAY, 0, "down", "web")
        memory.remember(digest.get(DAY)["items"], {}, DAY)
        assert [x["summary"] for x in memory.search("Shared")] == ["Second reader only."]
    assert [x["summary"] for x in memory.search("Shared")] == ["First reader only."]
    assert feedback.ratings()[0]["rating"] == "up"
    assert topics.get_topic("space")["category"] == "Science"


def test_private_media_keys_are_checked_before_signing(aws, monkeypatch):
    from quickread import audio

    monkeypatch.setenv("AUDIO_BUCKET", "qr-audio")
    for key in ["audio/2026-12-17/old.mp3", "images/" + "b" * 32 + "/2026-12-17/0.jpg", "audio/" + "a" * 32 + "/../other.mp3"]:
        with pytest.raises(PermissionError):
            audio.url(key)


def test_agentcore_topics_requires_a_single_use_server_grant_bound_to_the_turn(aws):
    from conftest import FakeLLM, text

    import main
    from quickread import agents, metering

    llm = metering.Metered(FakeLLM([[text("Okay")]]))
    forged = {"agent": "topics", "message": "hello", "reader": "a" * 32}
    assert "error" in main.handle(forged, "web-1", llm)
    granted = agents.chat_request("hello", "web-1")
    assert "error" in main.handle(granted, "web-2", llm)
    assert "error" in main.handle({**granted, "message": "other"}, "web-1", llm)
    assert main.handle(granted, "web-1", llm)["reply"] == "Okay"
    assert "error" in main.handle(granted, "web-1", llm)


def test_product_feedback_requires_current_consent_and_excludes_private_text(ledger_bucket, capsys):
    from quickread import accounts

    a = accounts.new(readers.current(), "one@example.com", "Private", "en")
    accounts.create(a)
    digest.store(DAY, {"items": [dict(ITEM, topic="PRIVATE MARKER", reason="PRIVATE MARKER")] * 3})
    feedback.record(DAY, 0, "down", "web")
    assert not feedback.shared()
    a = accounts.save(a, consent=True)
    feedback.record(DAY, 1, "up", "web")
    assert [r["item"] for r in feedback.shared()] == [1]
    assert not ledger_bucket("feedback")
    assert "PRIVATE MARKER" not in str(feedback.shared()) + capsys.readouterr().out
    a = accounts.save(a, consent=False)
    assert not feedback.shared()
    accounts.save(a, consent=True)
    assert not feedback.shared()
    assert len(feedback.ratings()) == 2


def test_qa_reports_require_three_contributors_per_measure_and_no_prior_history(aws):
    from quickread import accounts

    for n in range(3):
        uid = str(n) * 32
        a = accounts.new(uid, f"{n}@example.com", "Private name", "en")
        accounts.create(a)
        a = accounts.save(a, consent=True)
        with readers.scope(uid):
            for day in ("2026-12-16", DAY):
                comparisons.snapshot(
                    {
                        "day": day,
                        "mode": "shadow",
                        "diversity": {"baseline": 1},
                        "orders": {k: [ITEM["url"]] for k in ("original", "baseline", "personalized")},
                        "items": {ITEM["url"]: ITEM},
                        "leaks": 0,
                        "cost": 1,
                        "seconds": 2,
                    }
                )
            digest.store(DAY, {"items": [ITEM]})
            feedback.record(DAY, 0, "down", "web")
        if n < 2:
            assert not comparisons.aggregate(DAY)
    report = comparisons.aggregate(DAY)
    assert [r["day"] for r in report["history"]] == [DAY]
    assert report["month"] == 3 and "Private" not in str(report) and ITEM["url"] not in str(report)
    assert report["scores"]["historical"]["baseline"] == {"days": 3, "precision": 0, "ndcg": None}
    accounts.save(a, consent=False)
    assert not comparisons.aggregate(DAY)
